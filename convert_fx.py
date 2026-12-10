"""What is seen in an input box while the text typed there is converted (the keys themselves are in inputbox.py).

The box and its text are drawn by another program, so nothing can be done to the characters themselves. What is here
are layers laid over the box, showing a picture of it as it was a moment ago. Clicks pass through them and they never
take the keyboard.

- To take the text, the program selects everything in the box and copies it. A picture of the box lies over it
  meanwhile, so that selection is not seen; it is taken away again before the picture goes.
- When the result goes in, a picture of the box with its old text lies over it while the text is replaced underneath.
  Then the picture is taken away from left to right, a light on the edge where it goes: left of the light is the new
  text, right of it still the old. The light runs as far as the text does, not to the end of the box.

A box that does not say where it is on the screen is converted all the same, without any of this."""
import ctypes
import logging
import math
import os
import threading
import time
import types
from ctypes import wintypes

from PIL import Image, ImageChops, ImageGrab, ImageStat

import layered
import waiting_fx
from typing_fx import LIGHT, LIGHT_ON_DARK  # the same light as on a translation being typed in

log = logging.getLogger("fanyi")

MAX_HEIGHT, MAX_WIDTH = 420, 2200  # pixels at 100% scaling: a bigger editor (a page) is not covered whole


user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowDC.restype = wintypes.HDC
user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]


def window_part(window, box):
    """The part of a window that lies in box (left, top, right, bottom on the screen), as the window itself draws it:
    whatever lies over the window on the screen is not in it. (A look at the screen there shows a layer laid over
    it, not what is under the layer.) Outside the window the picture is black. OSError when the window gives none."""
    r = wintypes.RECT()
    if not window or not user32.GetWindowRect(window, ctypes.byref(r)) or r.right - r.left < 1 or r.bottom - r.top < 1:
        raise OSError("no window to ask")
    w, h = r.right - r.left, r.bottom - r.top
    window_dc = user32.GetWindowDC(window)
    dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, w, h)
    held = gdi32.SelectObject(dc, bitmap)
    try:
        if not user32.PrintWindow(window, dc, 2):  # (2: what a program draws by way of the graphics card as well)
            raise OSError("the window gave no picture of itself")
        head = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)  # a BITMAPINFOHEADER: top-down, 32 bits
        bits = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(dc, bitmap, 0, h, bits, ctypes.byref(head), 0):
            raise OSError("the picture of the window could not be read")
        whole = Image.frombuffer("RGB", (w, h), bits, "raw", "BGRX", 0, 1)
        return whole.crop((box[0] - r.left, box[1] - r.top, box[2] - r.left, box[3] - r.top))
    finally:
        gdi32.SelectObject(dc, held)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(dc)
        user32.ReleaseDC(window, window_dc)


dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def window_frame(window):
    """Where a window is on the screen, as far as it draws itself and is seen: (left, top, right, bottom). (Without
    the unseen edge that Windows keeps round a window for the mouse to take hold of, and without the title bar and
    border that Windows draws for it.) None when Windows does not say."""
    r, inner, corner = wintypes.RECT(), wintypes.RECT(), wintypes.POINT(0, 0)
    if not window:
        return None
    if dwmapi.DwmGetWindowAttribute(window, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0 or r.right <= r.left:  # (9: the frame as it is drawn)
        if not user32.GetWindowRect(window, ctypes.byref(r)) or r.right <= r.left:
            return None
    seen = (r.left, r.top, r.right, r.bottom)
    if user32.GetClientRect(window, ctypes.byref(inner)) and inner.right > 0 and inner.bottom > 0 and user32.ClientToScreen(window, ctypes.byref(corner)):
        own = (max(seen[0], corner.x), max(seen[1], corner.y), min(seen[2], corner.x + inner.right), min(seen[3], corner.y + inner.bottom))
        if own[2] > own[0] and own[3] > own[1]:
            return own
    return seen


user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_this_process = os.getpid()


def in_front(window, box, own=None):
    """Another window that lies in front of `window` where box (left, top, right, bottom on the screen) is, and that a
    look at the screen (grab) shows there; None when there is none, or `window` is not known. Such a window is
    visible, not minimized, not hidden away by Windows (cloaked: its own flyouts while they are not wanted, the
    windows of another desktop) and not layered (a look at the screen does not show those, nor the layers made
    here). The little preview of a program that comes up while the mouse rests on it in the taskbar is one: it lies
    in front of everything. What is asked is the order the windows lie in, not the screen.
    The program's own windows are not counted: they stay where they are until the user closes them (the translation
    laid over the place a screenshot was taken of, which a reply is often converted right below). They are told of
    instead, wherever they are: `own`, a list, is given those in front of `window`, the backmost first, so that what
    is laid over the box can go right below them (see Look._made)."""
    if not window:
        return None
    other = window
    for _ in range(2000):  # (the windows may be put in another order meanwhile: the walk never goes round and round)
        other = user32.GetWindow(other, 3)  # (3: the next window in front of it)
        if not other:
            return None
        if not user32.IsWindowVisible(other) or user32.IsIconic(other) or user32.GetWindowLongW(other, -20) & 0x80000:  # (-20, 0x80000: layered)
            continue
        cloaked, r = wintypes.DWORD(0), wintypes.RECT()
        if dwmapi.DwmGetWindowAttribute(other, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:  # (14: cloaked)
            continue
        owner = wintypes.DWORD(0)
        if user32.GetWindowThreadProcessId(other, ctypes.byref(owner)) and owner.value == _this_process:
            if own is not None:
                own.append(other)
            continue
        if dwmapi.DwmGetWindowAttribute(other, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0 or r.right <= r.left:  # (9: as it is drawn)
            if not user32.GetWindowRect(other, ctypes.byref(r)):
                continue
        if r.right <= r.left or r.bottom <= r.top:  # (of no size: it shows nothing, not even where it is)
            continue
        if r.left < box[2] and box[0] < r.right and r.top < box[3] and box[1] < r.bottom:
            return other
    return None


def grab(box):
    """What is on the screen in box (left, top, right, bottom), on whichever monitor that is. The layers made here are
    not in it: it shows what lies under them. Any other window in front of what is looked at is (see in_front)."""
    return ImageGrab.grab(bbox=box, all_screens=True)


def text_end(picture, inset):
    """How far to the right there is text in a picture of an input box; 0 when there is none. Whatever is not the
    plain background counts, except within `inset` pixels of the picture's edges: that is the box's own border."""
    if picture.width <= 2 * inset or picture.height <= 2 * inset:
        return 0
    grey = picture.convert("L").crop((inset, inset, picture.width - inset, picture.height - inset))
    ground = max(range(256), key=grey.histogram().__getitem__)  # the commonest shade is the background
    found = grey.point(lambda v: 255 if abs(v - ground) > 20 else 0).getbbox()
    return found[2] + inset if found else 0


def text_rows(picture, inset):
    """The lines of text in a picture of an input box, as boxes across it: [(left, top, right, bottom)]. A line is a
    run of rows in which something is not the plain background. The box's own border does not count: not at its left
    and right (within `inset` of those edges), and not above or below, where it is a rule all the way across. (No
    margin is left out at the top and bottom: a box may fit its letters closely.)"""
    w, h = picture.size
    if w <= 2 * inset or h < 3:
        return []
    rows, start = [], None
    marked, width = _marked(picture, inset)
    for y in range(h + 1):
        # (a row with a stroke or two in it is not text: the caret stands taller than the letters. Nor is one in which
        # something runs all the way across)
        inked = y < h and max(2, inset // 2) < marked[y] <= 0.8 * width
        if inked and start is None:
            start = y
        elif not inked and start is not None:
            if y - start >= 3:
                rows.append((inset, start, w - inset, y))
            start = None
    return rows


def _ground(picture, inset):
    """The shade of the plain background of a picture of an input box: the commonest one (looked for between `inset`
    of its left edge and of its right, where a border may be)."""
    grey = picture.convert("L")
    return max(range(256), key=grey.crop((inset, 0, grey.width - inset, grey.height)).histogram().__getitem__)


def _marked(picture, inset):
    """For each row of a picture of an input box, how many of its pixels are not the plain background (between `inset`
    of its left edge and of its right), and how many pixels there are in a row of that: ([count], width)."""
    w, h = picture.size
    ground = _ground(picture, inset)
    marks = picture.convert("L").crop((inset, 0, w - inset, h)).point(lambda v: 255 if abs(v - ground) > 20 else 0).tobytes()
    return [marks.count(b"\xff", y * (w - 2 * inset), (y + 1) * (w - 2 * inset)) for y in range(h)], w - 2 * inset


def line_rows(picture, inset):
    """The lines of text in a picture of an input box, each as (first, top, bottom, last) in rows of the picture:
    top..bottom are the rows that are plainly text (see text_rows); first..last has all of the line in it, also the
    tips of its tall and of its hanging letters, of which a row may hold only a pixel or two (a single y in a line
    hangs alone). What is between two lines goes to the upper one down to the first empty row, and to the lower one
    from there on; where no row between them is empty, they part at the emptiest."""
    rows = [(top, bottom) for _, top, _, bottom in text_rows(picture, inset)]
    if not rows:
        return []
    marked, width = _marked(picture, inset)

    def empty(y):
        return marked[y] == 0 or marked[y] > 0.8 * width

    parts = [0]  # where each line's share of the rows begins
    for (_, above), (below, _) in zip(rows, rows[1:]):
        between = range(above, below)
        parts.append(next((y for y in between if empty(y)), min(between, key=marked.__getitem__)))
    parts.append(picture.height)
    found = []
    for k, (top, bottom) in enumerate(rows):
        first, last = top, bottom
        while first > parts[k] and not empty(first - 1):
            first -= 1
        while last < parts[k + 1] and not empty(last):
            last += 1
        found.append((first, top, bottom, last))
    return found


def bar_width(picture, inset, scale):
    """How wide a band at the right edge of a picture of an input box holds a bar to scroll its text by; 0 when none
    is to be seen. A box that scrolls what is in it by itself (one in a page) has that bar within its own rectangle.
    Its knob stands across the lines, in the rows between them as well, and is not a letter of any of them: taken
    for text, it makes one line of several. It is told by that: something a little way in from the right edge, at
    most, that goes straight down from one line of the text through every empty row under it to the next (the
    faintest shade off the paper counts: what the knob runs in is the bar's as well)."""
    w, h = picture.size
    zone = min(round(24 * scale), w // 4)
    if zone <= inset or h < 3:
        return 0
    rows = text_rows(picture.crop((0, 0, w - zone, h)), inset)  # the lines, by what is left of that band
    ground = _ground(picture, inset)
    marks = picture.convert("L").crop((w - zone, 0, w - inset, h)).point(lambda v: 255 if abs(v - ground) > 6 else 0)
    first = None  # the first column of the band with such a thing in it
    for (_, _, _, above), (_, below, _, _) in zip(rows, rows[1:]):
        if below > above:
            through = marks.crop((0, above, marks.width, below)).resize((marks.width, 1), Image.BOX).tobytes()
            at = through.find(b"\xff")
            if at >= 0:
                first = at if first is None else min(first, at)
    return 0 if first is None else zone - first


def rows_down(upper, lower, expected, slack):
    """By how many rows one view of a text (lower) is further down than another view of it (upper), the two of one
    size: what is at the bottom of the one is at the top of the other. Looked for within `slack` rows of `expected`
    (what the caller was told), the nearest first. None when the two have nothing in common there, or too little to
    tell by."""
    w, h = upper.size
    least = max(4, h // 8)  # so many rows of the one must be in the other

    def alike(d):
        marks = ImageChops.difference(upper.crop((0, d, w, h)), lower.crop((0, 0, w, h - d))).convert("L").point(lambda v: 255 if v > 10 else 0)
        return marks.histogram()[255] <= max(8, w * (h - d) // 500)

    for d in sorted(range(expected - slack, expected + slack + 1), key=lambda d: abs(d - expected)):
        if 0 < d <= h - least and alike(d):
            return d
    return None


def caret(picture, inset, left=None, right=None):
    """The caret in a picture of an input box, when it is to be seen there and stands after the last letter of the
    last line: (left, top, right, bottom) in the picture, else None. It is a thin upright stroke that is taller than
    the letters of its line. left, right: how far in from the picture's edges the text begins at the earliest."""
    rows = text_rows(picture, inset)
    w, h = picture.size
    left, right = inset if left is None else left, inset if right is None else right
    if not rows or w <= left + right:
        return None
    _, top, _, bottom = rows[-1]
    ground = _ground(picture, inset)
    marks = picture.convert("L").point(lambda v: 255 if abs(v - ground) > 20 else 0)
    found = marks.crop((left, top, w - right, bottom)).getbbox()
    if not found:
        return None
    x = left + found[2] - 1  # the last column of the line with something in it

    def stroke(column):  # what is marked in a column, when it runs through all the rows of the line's letters
        marked = marks.crop((column, 0, column + 1, h)).tobytes()
        return None if 0 in marked[top:bottom] else marked

    marked = stroke(x)
    if not marked:
        return None
    first, last = top, bottom
    while first > 0 and marked[first - 1]:
        first -= 1
    while last < h and marked[last]:
        last += 1
    if top - first + last - bottom < 2:  # no taller than the letters: one of them (an l, a bar)
        return None
    wide = 1
    while x - wide >= left and stroke(x - wide):
        wide += 1
    return (x - wide + 1, first, x + 1, last) if wide <= max(2, inset // 3) else None


def rows_across(picture, inset):
    """The rows of a picture of an input box in which something runs all the way across: its border above and below,
    a rule. (Between `inset` of its left edge and of its right.)"""
    if picture.width <= 2 * inset:
        return set()
    marked, width = _marked(picture, inset)
    return {y for y, count in enumerate(marked) if count > 0.8 * width}


def sides(picture, inset):
    """How far in from its left edge and from its right the text of an input box begins at the earliest, by a picture
    of the box (of its own rectangle): (left, right) in pixels. `inset` at a side where the box has a border of its
    own: something is drawn down that side also where no line of text is. 0 at a side where it has none: a box may
    fit its text closely, the first letter of a line standing at its very edge."""
    w, h = picture.size
    if w <= 4 * inset or h < 3:
        return inset, inset
    marked, width = _marked(picture, inset)
    text = {y for _, top, _, bottom in text_rows(picture, inset) for y in range(top, bottom)}
    free = [y for y in range(h) if y not in text and marked[y] <= 0.8 * width]  # the rows in which no text is, nor a rule
    ground = _ground(picture, inset)
    found = []
    for left in (0, w - inset):
        marks = picture.convert("L").crop((left, 0, left + inset, h)).point(lambda v: 255 if abs(v - ground) > 20 else 0).tobytes()
        drawn = sum(1 for y in free if b"\xff" in marks[y * inset:(y + 1) * inset])
        found.append(inset if drawn >= max(2, len(free) / 2) else 0)
    return tuple(found)


def letters(picture, scale, margins=None):
    """Where the light may fall on a picture of an input box, and how strongly (an L picture of its size): on the
    strokes of its letters and nowhere else. (No glow round them: over a few words that reads as a small blue box.)
    margins: how far in from its left and right edge the text begins at the earliest (see sides; None: a border's
    width)."""
    inset = max(4, round(6 * scale))
    left, right = margins or (inset, inset)
    lines = [types.SimpleNamespace(box=(left, top, picture.width - right, bottom)) for _, top, _, bottom in text_rows(picture, inset)]
    if not lines:
        return Image.new("L", picture.size, 0)
    return waiting_fx.text_glow(picture.convert("RGB"), lines, halo=False)[0]


def frame_round(picture, box, scale):
    """The frame an input box stands in, by a picture of its window: (left, top, right, bottom) in the picture. A chat
    program's box stands in a frame wider and taller than itself, with buttons at either end of it, and that frame is
    what is seen as the box: it grows when the box does. The frame is the patch of the box's own paper that the box
    lies in. It ends, above and below, where something else is drawn all across the box's width (a border, or the
    page beyond), and at either side where the paper just inside those two edges ends (its corners may be round: the
    sides are then a little further out, as far as the paper goes between the two). A border belongs to it.
    Where no such frame is found a little way above and below the box: the box itself."""
    own = tuple(int(v) for v in box)
    w, h = picture.size
    x0, y0, x1, y1 = max(0, own[0]), max(0, own[1]), min(w, own[2]), min(h, own[3])
    if x1 - x0 < 8 or y1 - y0 < 4:
        return own
    picture = picture.convert("RGB")
    inside = picture.crop((x0, y0, x1, y1))
    shades = inside.getcolors(inside.width * inside.height)
    paper = max(shades, key=lambda found: found[0])[1]
    reach, thick = round(120 * scale), max(2, round(4 * scale))
    # (everything in the box may be selected: nearly all of it is then the colour of the selection. Its paper is what
    # is right round it, above and below, when that is in the box as well: at the ends of its lines)
    close = [picture.crop(part) for part in ((x0, max(0, y0 - thick - 2), x1, y0), (x0, y1, x1, min(h, y1 + thick + 2))) if part[3] > part[1]]
    about = {}
    for count, shade in (one for part in close for one in part.getcolors(part.width * part.height)):
        about[shade] = about.get(shade, 0) + count
    most = max(about, key=about.get) if about else paper
    if most != paper and 50 * sum(count for count, shade in shades if shade == most) >= inside.width * inside.height:
        paper = most
    ay0, ay1 = max(0, y0 - reach), min(h, y1 + reach)
    area = picture.crop((0, ay0, w, ay1))
    bands = ImageChops.difference(area, Image.new("RGB", area.size, paper)).split()
    other = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2]).point(lambda v: 255 if v > 6 else 0)  # where something other than the paper is
    ah, by0, by1 = area.height, y0 - ay0, y1 - ay0
    across = other.crop((x0, 0, x1, ah)).resize((1, ah), Image.BOX).tobytes()  # for each row: how much of the box's width is other than paper
    top = next((y for y in range(by0 - 1, -1, -1) if across[y] >= 204), None)
    bottom = next((y for y in range(by1, ah) if across[y] >= 204), None)
    if top is None or bottom is None or bottom - top < 3:
        return own
    marks, colours = other.tobytes(), area.load()

    def alike(one, other_one):
        return all(abs(a - b) <= 24 for a, b in zip(one, other_one))

    def outer(x, y, dx, dy):
        """From the first place that is not paper, on outwards: how many more places a border goes on (one colour,
        and thin). 0 when it is no border but something that goes on and on (the page beyond the frame): the frame
        then ends where its paper does, one place further in (-1)."""
        tone, more = colours[x, y], 0
        while more <= thick:
            x, y = x + dx, y + dy
            if not (0 <= x < w and 0 <= y < ah) or not marks[y * w + x] or not alike(colours[x, y], tone):
                return more
            more += 1
        return -1

    middle, first, last = (x0 + x1) // 2, top + 1, bottom - 1  # (first, last: the rows of paper next to those two edges)
    top -= outer(middle, top, 0, -1)
    bottom += outer(middle, bottom, 0, 1)
    edges = []
    for start, step in ((x0 - 1, -1), (x1, 1)):
        # along the first row of paper under the frame's top edge, and the last above its bottom edge, from the box
        # outwards: where that paper ends (the further of the two: something may stand in the way of one)
        ends = []
        for y in (first, last):
            row = marks[y * w:(y + 1) * w]
            at = row.rfind(b"\xff", 0, max(0, start + 1)) if step < 0 else row.find(b"\xff", min(w, start))
            ends.append(at if at >= 0 else (-1 if step < 0 else w))
        end = (min(ends) if step < 0 else max(ends)) if ends else (-1 if step < 0 else w)
        if not 0 <= end < w:
            edges.append(0 if step < 0 else w)  # (it goes on to the edge of the window: a band across all of it)
            continue
        # a round corner: between its top and its bottom the frame reaches a little further out than that
        most = min((last - first) // 2 + 3, round(48 * scale))
        best = (end, first)
        for y in range(first, last + 1):
            row = marks[y * w:(y + 1) * w]
            if step < 0:
                at = row.rfind(b"\xff", max(0, end - most), end + 1)
                if 0 <= at < best[0]:
                    best = (at, y)
            else:
                at = row.find(b"\xff", end, min(w, end + most + 1))
                if at > best[0]:
                    best = (at, y)
        end = best[0] + step * outer(best[0], best[1], step, 0)
        edges.append(end if step < 0 else end + 1)
    return (min(edges[0], x0), ay0 + top, max(edges[1], x1), ay0 + bottom + 1)


def spill(lines, box, scale):
    """How far above and below its own rectangle (box) an input box is drawn on, in pixels. What a program draws for a
    line of text reaches a pixel or two out of a box that fits its lines closely: the caret, the colour of a
    selection, the tips of tall and of hanging letters. Where the program says where its lines are (lines), they
    tell how far: that much and a pixel more. Never less than a few pixels."""
    more = max(2, round(3 * scale))
    most = round(8 * scale)  # (a line that is further out than this is one the box does not show: scrolled away)
    for line in lines[:40]:
        for out in (box[1] - math.floor(line[1]), math.ceil(line[3]) - box[3]):
            if 0 < out <= most:
                more = max(more, out + 1)
    return more


def seen_part(box, lines, look, room=None):
    """The part of an input box that is to be seen. A box that has stopped growing and scrolls what is in it may give
    its rectangle (box) as tall as all its text: most of that is out of sight, scrolled away, and what is on the
    screen in its place is something else (what stands above the box). The lines a program tells of (lines) are
    those in sight. Where the box reaches far beyond them and something else is to be seen there, it ends at them.
    A box with room in it (made taller than its text) is all box: there, only plain paper is beyond the lines.
    look(rectangle): a picture of that part of the screen. room: how much room the box had above and below its lines
    a moment ago, when that is known (the text in it has been replaced since): whatever it has more of now is text
    out of sight, and no picture is needed to tell. Returns box, cut short or not."""
    lines = [l for l in (lines or ()) if l[2] - l[0] >= 1 and l[3] - l[1] >= 1]
    if not box or not lines:
        return box
    x0, y0, x1, y1 = box
    top, bottom = min(l[1] for l in lines), max(l[3] for l in lines)
    if room:
        return (x0, max(y0, top - room[0]), x1, min(y1, bottom + room[1]))
    far = 1.5 * max(l[3] - l[1] for l in lines)  # (a little room round its text is the box's own)
    if top - y0 <= far and y1 - bottom <= far:
        return box
    try:
        whole = tuple(int(v) for v in box)
        picture = look(whole).convert("RGB")
        side = min(24, picture.width // 4)  # (not what is at its sides: a bar to scroll it by)

        def other(part):  # is there anything in this part of the picture that an empty part of the box would not have?
            if part[3] - part[1] < 3:
                return False
            marked, _ = _marked(picture.crop(part), side)
            written = sum(1 for count in marked if count > 8)
            paper = _ground(picture.crop((0, max(0, int(top) - whole[1]), picture.width, max(1, int(bottom) - whole[1]))), side)
            return written >= 3 or abs(_ground(picture.crop(part), side) - paper) > 12

        if top - y0 > far and other((0, 0, picture.width, int(top) - whole[1])):
            y0 = top
        if y1 - bottom > far and other((0, int(bottom) - whole[1], picture.width, picture.height)):
            y1 = bottom
    except Exception:  # the screen cannot be looked at: the box is as the program says
        return box
    return (x0, y0, x1, y1)


def box_picture(session, scale):
    """Where the session's input box is on the screen, and what is there now: ((left, top, right, bottom), picture,
    spill). The rectangle is the box's own and `spill` pixels more above and below it: the box is drawn on that
    far (see spill). Of an editor as big as a page only the part where its text is, when that is a few lines; of a
    box that scrolls what is in it, the part that is seen (see seen_part). None when the program does not say where
    the box is, or there is too much of it."""
    box = session.box_rect()
    try:
        lines = list(session.box_lines())
    except Exception:
        lines = []
    if not box or box[3] - box[1] > MAX_HEIGHT * scale or box[2] - box[0] > MAX_WIDTH * scale:
        some = [l for l in lines if l[2] - l[0] >= 4 and l[3] - l[1] >= 4][:40]
        if not some:
            return None
        box = (min(l[0] for l in some), min(l[1] for l in some), max(l[2] for l in some), max(l[3] for l in some))
        if box[3] - box[1] > MAX_HEIGHT * scale or box[2] - box[0] > MAX_WIDTH * scale:
            return None
    else:
        box = seen_part(box, lines, grab)
    box = tuple(int(v) for v in box)
    if box[2] - box[0] < 4 or box[3] - box[1] < 4:
        return None
    more = spill(lines, box, scale)
    box = (box[0], box[1] - more, box[2], box[3] + more)
    return box, grab(box), more


class Cover(layered.LayeredAnimation):
    """A picture of the box as it is, laid over it: what happens underneath is not seen. Told to go(), the picture is
    taken away from left to right."""

    SPEED = 700      # pixels a second (at 100% scaling) at which the edge travels
    SHORTEST, LONGEST = 0.35, 0.80  # seconds it takes, whatever the width
    EDGE = 56        # pixels over which the picture thins out (at 100% scaling)
    WAIT = 6.0       # seconds after which it goes anyway: a picture is never left lying over a box

    def __init__(self, box, picture, scale):
        """box: (left, top, right, bottom) on the screen; picture: what is there now."""
        self.box, self.scale = box, scale
        self.picture = picture.convert("RGBA")
        self.go_at = None  # when the picture starts to go (None: nobody has said so yet)
        super().__init__(box[0], box[1], box[2] - box[0], box[3] - box[1])

    # --- for the caller, from any thread ---
    def up(self, timeout=0.25):
        """Wait until the picture is on the screen: what is done to the box after that is not seen. False when it
        did not get there in time."""
        end = time.perf_counter() + timeout
        while not self.shown and self.alive and time.perf_counter() < end:
            time.sleep(0.004)
        if self.shown:
            time.sleep(1.5 / self.hz)  # (handed to Windows; it is on the glass at the next refresh of the screen)
        return self.shown

    def go(self, after=0.0):
        """Start taking the picture away, `after` seconds from now: what is underneath may need a moment to be drawn.
        Said more than once, the first time counts."""
        if self.go_at is None:
            self.go_at = time.perf_counter() + after

    def close(self):
        """Off at once."""
        self.close_now()

    # --- on the layer's own thread ---
    def prepare(self):
        if self.picture.size != (self.width, self.height):
            self.picture = self.picture.resize((self.width, self.height))
        self.edge = max(6, round(self.EDGE * self.scale))
        ramp = Image.new("L", (self.edge, 1))
        ramp.putdata([round(255 * (i / self.edge) ** 1.5) for i in range(self.edge)])
        self.ramp = ramp.resize((self.edge, self.height))
        self.ahead = self.edge  # pixels right of where the picture ends that a frame still changes,
        self.behind = 0         # ... and left of it
        self.laid = False       # is the whole picture in the window yet?
        self.clear = 0          # left of here nothing of the layer is left: no more is drawn there
        self.distance = None    # how far the edge travels (known when it sets off)

    def _set_off(self):
        """The edge is about to move: how far it has to go."""
        return self.width + self.edge

    def _piece(self, front, a, b):
        """Columns a..b of the layer when the picture is gone left of `front`: the picture, thinning out towards it."""
        piece = self.picture.crop((a, 0, b, self.height))
        mask = Image.new("L", (b - a, self.height), 0)
        if front + self.edge < b:
            mask.paste(255, (max(0, front + self.edge - a), 0, b - a, self.height))
        mask.paste(self.ramp, (front - a, 0))
        piece.putalpha(mask)
        return piece

    def draw(self, now):
        updates = []
        if not self.laid:
            updates.append((0, 0, self.width, self.height, layered.premultiplied_bgra(self.picture)))
            self.laid = True
        if self.go_at is None and now - self.start > self.WAIT:
            self.go_at = now
        if self.go_at is None or now < self.go_at:
            return 1.0, updates
        if self.distance is None:
            self.distance = self._set_off()
            self.took = min(self.LONGEST, max(self.SHORTEST, self.distance / (self.SPEED * self.scale)))
        p = (now - self.go_at) / self.took
        if p >= 1:
            return None
        p = p * p * (3 - 2 * p)  # slow to set off, slow to arrive
        front = round(-self.edge + self.distance * p)
        a, b = self.clear, min(self.width, front + self.ahead)  # only the stretch that changes is drawn again
        if b > a:
            updates.append((a, 0, b, self.height, layered.premultiplied_bgra(self._piece(front, a, b))))
            self.clear = max(a, min(self.width, front - self.behind))
        return 1.0, updates


class Change(Cover):
    """The new text is typed in over the old, from its beginning: the way a translation is typed in.

    A picture of the box with its old text lies over the box while the new text goes in underneath, and over the
    room round the box that it may grow into (see Look.replacing): nothing of the new text is seen before its turn.
    Told to go(), the layer shows the typing: the lines of the new text come out one after the other from the first,
    each from left to right. Behind the place the typing is at, the new letters come out with a soft light on them
    that trails off (on the letters only, never a band of colour across the box); a little ahead of it the old text
    fades out, so that a new letter always comes out on clear paper; what the typing has not got to is as it was.

    The new text may take more lines than the old. The box then does not grow first and get filled afterwards: the
    typing starts where the old text starts, in the box as it was, and the box grows by a line each time the typing
    gets to the end of one, the way it does under anybody's hands. What the layer shows at each such stage is put
    together from the two pictures there are: the screen as it was, and the screen as it now is beneath the layer
    (a box that grows upwards has its first lines further down while it is still short).

    The layer is the box's and nothing else's. From the moment the typing sets off it holds back only the frame the
    box stands in, as tall as that frame is in the end: all that is outside it is the screen itself, as its program
    draws it. What the program does out there when the box grows (it sends what was above the box up, all at once;
    it puts a button above the grown frame) is seen as it happens, and nothing of it is acted out by the layer. The
    room in that frame which the box has yet to grow into shows what the frame is growing over, where that stays,
    and plain paper where it has gone. When the last line is being typed the layer holds back only what of that
    line is still to come, and at the end it is gone.

    The new text may also take more lines than the box ever shows: the box stops growing and scrolls, and what it
    shows in the end is the end of the text. The typing is of the text all the same, from its first line: the layer
    is given what the box shows with its text sent to the top, and each view further down (see go()). Once the box
    is as tall as it gets, each new line comes in at its bottom and what is above goes up a line, the first out of
    sight, the way it does under anybody's hands; the layer then holds back the box alone, all of it, until the
    last line."""

    SPEED = 620      # pixels a second (at 100% scaling) at which the typing travels
    SHORTEST, LONGEST = 0.55, 1.40  # seconds the typing of one line takes, whatever its length
    MORE = 0.22      # seconds more for each further line (several lines go faster than one, not as many times as long)
    COMES = 46       # pixels behind the place of the typing over which a new letter comes out (at 100% scaling)
    AHEAD = 0.3      # of a line's height: clear paper between the newest letter and the old text
    SOFT = 2.0       # of a line's height: the old text fades out over this, ahead of that
    TAIL = 190       # pixels of light on the letters behind the place of the typing (at 100% scaling)
    PEAK = 1.0       # how much of the light the letters get where it is brightest (waiting_fx.TINT of it reaches their colour)
    ROOM = 10        # pixels past the end of the text that the typing still travels (at 100% scaling)
    SETTLE = 0.5     # seconds, at most, that the screen is given to show the new text before the typing sets off
    MOST = 6.0       # seconds the typing takes at the very most, however many lines there are

    def __init__(self, box, picture, scale, under=None, core=None, where=None, spill=None, before=None):
        """box, picture: what the layer covers, and what is there now. core: where in it the input box is (left, top,
        right, bottom within the picture; None: it is all the box). under(): what is on the screen beneath the layer
        (the box with its new text); asked once, on setting off. where(): where in the layer the box is by then.
        spill: how many pixels above and below its own rectangle the box is drawn on (see spill(); None: a few).
        before: what under() would have given when the picture was taken (the window as it draws itself: something
        else may lie over it on the screen, and is then in the picture but not in this); None: the picture itself."""
        self.before = before
        self.under = under or (lambda: grab(self.box))
        self.core = tuple(core) if core else (0, 0, box[2] - box[0], box[3] - box[1])
        self.where = where or (lambda: None)
        self.told = None  # where the box is now, as go() was told
        self.pages = None  # what the box shows from the top of its text down, when it holds more than it shows (see go())
        self.landed_at = None  # when the new text went in beneath the layer (None: it has not yet)
        self.shown_early = threading.Event()  # set once the layer shows the box as it is before the typing, and nothing else
        self.spill = max(2, round(3 * scale)) if spill is None else spill
        super().__init__(box, picture, scale)

    def landed(self, where=None):
        """The new text is in beneath the layer, though the typing is not to set off yet (where: where in the layer
        the box is now, if the caller knows). From now on the layer looks at the screen, and as soon as that shows
        the new text it stops showing the old picture round the box: what was above the box may have gone up, all at
        once, and a picture of where it was would show a line of it twice. It shows the box as it is before the
        typing (as tall as it was, its old text in it) and nothing else. go() says this too."""
        if self.landed_at is None:
            self.told = where or self.told
            self.landed_at = time.perf_counter()

    def go(self, after=0.0, where=None, pages=None):
        """where: where in the layer the box is now that the new text is in, if the caller knows. pages: for a box
        that holds more than it shows, what is beneath the layer with the text sent to its top, then a view further
        down each time, and at last as it is in the end: [(rows down from the top, as far as the caller can say,
        picture)]. Each has something in it of the one before. The layer then does not look at the screen itself."""
        if self.go_at is None:
            self.told, self.pages = where or self.told, pages or None
        if self.landed_at is None:
            self.landed_at = time.perf_counter()
        super().go(after)

    def prepare(self):
        super().prepare()
        s = self.scale
        self.tail, self.comes = max(1, round(self.TAIL * s)), max(4, round(self.COMES * s))
        dark = ImageStat.Stat(self.picture.convert("L").crop(self.core)).mean[0] < 110
        self.tint = LIGHT_ON_DARK if dark else LIGHT
        peak = self.PEAK * (0.8 if dark else 1.0)
        trail = Image.new("L", (self.tail, 1))  # the light behind the place of the typing: brightest at the newest letter
        trail.putdata([round(255 * peak * (i / self.tail) ** 2.2) for i in range(self.tail)])
        self.trail = trail
        coming = Image.new("L", (self.comes, 1))  # how much of a new letter is out, behind the place of the typing
        coming.putdata([round(255 * (1 - i / self.comes)) for i in range(self.comes)])
        self.coming = coming
        self.lines = None    # the lines of the typing (known when it sets off)
        self.typing = False  # has the typing set off?
        self.early = None    # the first look at the screen that showed the new text: the layer was laid out by it, for the time being
        self.simple = False  # the screen could not be read: the old picture is simply taken away
        self.stage = None    # how many lines tall the box is in what the layer shows now
        self.hold = None     # where the top of the caret is kept out of sight, and what is shown there: (box, picture)

    def _within(self, box):
        """A box given in the layer's own pixels, kept within the layer; None when nothing of it is."""
        if not box:
            return None
        x0, y0, x1, y1 = max(0, int(box[0])), max(0, int(box[1])), min(self.width, int(box[2])), min(self.height, int(box[3]))
        return (x0, y0, x1, y1) if x1 - x0 >= 8 and y1 - y0 >= 8 else None

    def _beneath(self):
        """What is on the screen beneath the layer, once the new text is drawn there. The program takes a moment to
        draw it, and its box to grow: looked at too soon, the screen still shows the old text, and the typing would
        be laid out by that. So it is looked at until it is no longer what the layer shows and has stood still for
        two looks; for SETTLE seconds at most (a text replaced by the very same text changes nothing)."""
        end = time.perf_counter() + self.SETTLE
        shown, seen = self.picture.convert("RGB"), []
        # (standing still: but for something small that goes on changing by itself, a wheel that turns, a clock. It
        # never stands still, and the layer may lie over all of a window)
        little = max(400, self.width * self.height // 400)

        def unlike(one, other):  # in how many places two looks differ
            return ImageChops.difference(one, other).convert("L").point(lambda v: 255 if v > 10 else 0).histogram()[255]

        while True:
            now = self.under().convert("RGB")
            if now.size != (self.width, self.height):
                now = now.resize((self.width, self.height))
            changed = ImageChops.difference(now, shown).getbbox() is not None
            settled = len(seen) >= 2 and all(unlike(now, earlier) <= little for earlier in seen[-2:])
            if (changed and settled) or time.perf_counter() > end:
                return now
            seen.append(now)
            time.sleep(0.03)

    def _as_layer(self, picture):
        picture = picture.convert("RGB")
        return picture if picture.size == (self.width, self.height) else picture.resize((self.width, self.height))

    def _lay_pages(self, inset):
        """The views the layer was given of a box that holds more than it shows (see go()), put together into one
        picture of all its text. Returns what the typing needs of that, or None when they cannot be put together
        (the typing is then of what the box shows in the end):
        tall: all the text, as wide as the box, the rows of the first view at its top; still: the rows of the box
        between which the text moves (above and below them is what stays whatever is shown); down: how many rows
        further down the last view is than the first; first, pitch: where the first line's share of `tall` begins,
        and how many rows a line has; count: how many lines there are; full: how many of them are whole in the
        first view; bar: how wide a bar to scroll by stands at the box's right edge; beside: the columns of the
        layer in which one stands beside the box instead (its knob is somewhere else in the last view than in the
        first), or None; top, last: all the layer with the text at its top and as it is in the end (without the
        caret; in `top` the bar is as it is in the end, too); stroke, row: where in the box the caret is in the
        end, if it is to be seen, and the rows of its last line that are plainly text."""
        x0, y0, x1, y1 = self.at
        w, h = x1 - x0, y1 - y0
        pictures = [self._as_layer(picture) for _, picture in self.pages]
        views = [picture.crop(self.at) for picture in pictures]
        if len(views) < 2 or w <= 4 * inset:
            return None
        bar = max(bar_width(view, inset, self.scale) for view in (views[0], views[-1]))
        a, b = inset, w - max(inset, bar, min(round(24 * self.scale), w // 4))  # (compared where text is, not a bar)
        # the rows in which anything is another from one view to the next: between them the text moves
        other = Image.new("L", (1, h), 0)
        for view in views[1:]:
            marks = ImageChops.difference(views[0].crop((a, 0, b, h)), view.crop((a, 0, b, h))).convert("L").point(lambda v: 255 if v > 10 else 0)
            other = ImageChops.lighter(other, marks.resize((1, h), Image.BOX).point(lambda v: 255 if v else 0))
        moved = other.getbbox()
        if not moved:
            return None
        r0, r1 = moved[1], moved[3]
        offsets = [0]
        for (said, _), (before, _), upper, lower in zip(self.pages[1:], self.pages, views, views[1:]):
            d = rows_down(upper.crop((a, r0, b, r1)), lower.crop((a, r0, b, r1)), round(said - before), max(4, round(6 * self.scale)))
            if d is None:
                return None
            offsets.append(offsets[-1] + d)
        down = offsets[-1]
        end = views[-1]
        paper = max(end.getcolors(w * h), key=lambda found: found[0])[1]
        stroke = caret(end, inset, inset, max(inset, bar))
        if stroke:
            end = end.copy()
            end.paste(paper, stroke)
        tall = Image.new("RGB", (w, down + h), paper)
        tall.paste(views[0].crop((0, 0, w, r0)), (0, 0))
        for off, view in zip(offsets, views[:-1] + [end]):
            tall.paste(view.crop((0, r0, w, r1)), (0, off + r0))
        tall.paste(end.crop((0, r1, w, h)), (0, down + r1))
        # its lines: they stand a whole number of line heights apart (a line may be empty: the rows of text only show
        # where there are letters), and each has as many rows as that
        found = line_rows(tall.crop((0, 0, w - bar, tall.height)), inset)
        if len(found) < 2:
            return None
        tops = [top for _, top, _, _ in found]
        gaps = sorted(below - above for above, below in zip(tops, tops[1:]))
        rough = gaps[len(gaps) // 2]
        places = [0]
        for above, below in zip(tops, tops[1:]):
            places.append(places[-1] + max(1, round((below - above) / rough)))
        mean_place, mean_top = sum(places) / len(places), sum(tops) / len(tops)
        pitch = sum((k - mean_place) * (t - mean_top) for k, t in zip(places, tops)) / sum((k - mean_place) ** 2 for k in places)
        if pitch < 6:
            return None
        first = sum((ink_first + ink_last) / 2 - k * pitch for (ink_first, _, _, ink_last), k in zip(found, places)) / len(found) - pitch / 2
        count = places[-1] + 1
        # (whole in the first view: every line down to the first whose letters go on below the rows in which that view
        # is another than the rest. Of that one the view has the top at most, and it is not typed there)
        under = next(((k, ink_first) for (ink_first, _, _, ink_last), k in zip(found, places) if ink_last > r1), None)
        if under is None or under[0] < 1 or down < 2:
            return None
        full = under[0]
        top = pictures[0].copy()
        cut = max(r0, min(under[1], round(first + full * pitch)))
        if cut < r1:
            top.paste(paper, (x0 + a, y0 + cut, x0 + b, y0 + r1))
        near, beside = min(round(24 * self.scale), self.width - x1), None
        if near > 0:
            marks = ImageChops.difference(pictures[0].crop((x1, y0, x1 + near, y1)), pictures[-1].crop((x1, y0, x1 + near, y1))).convert("L").point(lambda v: 255 if v > 10 else 0).getbbox()
            more = max(1, round(2 * self.scale))  # (what stands at the ends of the bar may be a little wider than its knob)
            beside = marks and (max(x1, x1 + marks[0] - more), min(x1 + near, x1 + marks[2] + more))
        for left, right in ((x1 - bar, x1), beside or (0, 0)):
            if right > left:
                top.paste(pictures[-1].crop((left, y0, right, y1)), (left, y0))
        last = pictures[-1].copy()
        last.paste(end, (x0, y0))
        _, row_top, row_bottom, _ = found[-1]
        return types.SimpleNamespace(tall=tall, still=(r0, r1), down=down, first=first, pitch=pitch, count=count, full=full, bar=bar, beside=beside,
                                     top=top, last=last, stroke=stroke, row=(y0 + row_top - down, y0 + row_bottom - down))

    def _lay_out(self, look=None):
        """The new text is in. Where its lines are, how the box has grown, and the way the typing goes: for each line
        [how far along the way it begins, how far its text reaches, how far it is settled]. Returns the length of the
        whole way. look: what is beneath the layer, when it has been looked at already."""
        self.inset = inset = max(4, round(6 * self.scale))
        room = round(self.ROOM * self.scale)
        self.was = self.picture.convert("RGB")
        try:
            box = self._within(self.told or self.where())
        except Exception:
            box = None
        core = self._within(self.core) or (0, 0, self.width, self.height)
        # (a little more than the box itself, above and below: in a box that fits its line closely the tips of tall and
        # of hanging letters, and of the caret, reach a pixel or two out of it)
        spill, own = self.spill, box or core
        self.own = own
        core, box = ((b[0], max(0, b[1] - spill), b[2], min(self.height, b[3] + spill)) for b in (core, own))
        self.at = x0, y0, x1, y1 = box
        # a box that holds more than it shows, and the layer was given what it shows from the top of its text down:
        # the typing is laid out by the first of those views, and goes on from there through the rest (long). Else, and
        # when those views cannot be put together, by what the box shows in the end
        long = None
        if self.pages:
            try:
                long = self._lay_pages(inset)
            except Exception as e:
                log.warning("Convert: the views of a text that is more than its box shows could not be put together (%s)", type(e).__name__)
            now = long.top if long else self._as_layer(self.pages[-1][1])
        else:
            now = look if look is not None else self._beneath()
        self.now = now
        inside = now.crop(self.at)
        self.paper = max(inside.getcolors(inside.width * inside.height), key=lambda found: found[0])[1]
        # how far in from its left and right edge the box's text may begin: past its border, where it has one
        left, right = sides(now.crop(own), inset)
        # (a bar at its right edge by which the box scrolls its text is no text: its knob is not a letter of any line)
        bar = max(bar_width(inside, inset, self.scale), long.bar if long else 0)
        # (the columns such a bar stands in, in the box or beside it, and what each of those columns is like in the
        # box as it was, with no bar: its commonest colour there. While the box is still growing they are shown so,
        # see _stage)
        self.bars = []
        for columns in ((x1 - bar, x1) if bar else None, long.beside if long else None):
            if columns and core[3] - core[1] > 2 * spill:
                tones = Image.new("RGB", (columns[1] - columns[0], 1))
                for x in range(*columns):
                    column = self.was.crop((x, core[1] + spill, x + 1, core[3] - spill))
                    tones.putpixel((x - columns[0], 0), max(column.getcolors(column.height), key=lambda found: found[0])[1])
                self.bars.append((columns[0], columns[1], tones))
        right, xt = max(right, bar), x1 - bar
        self.xt = xt
        self.left, self.right = x0 + left, x1 - right
        # the caret, if it is to be seen after the new text: it stands taller than the letters, in lines set closely
        # its top is among the hanging letters of the line above. The layer works with the screen without it: the
        # lines are found as the letters lie, and the caret is in nothing that the layer shows of the screen
        stroke = caret(inside, inset, left, right)
        if stroke:
            inside = inside.copy()
            inside.paste(self.paper, stroke)
        self.clean = now.copy()
        self.clean.paste(inside, self.at[:2])
        text = inside.crop((0, 0, xt - x0, inside.height))  # the box as far as its text goes
        found = line_rows(text, inset)
        rows = [(top + y0, bottom + y0) for _, top, bottom, _ in found] or [(y0, y1)]  # the rows that are plainly text,
        inks = [(first + y0, last + y0) for first, _, _, last in found] or [(y0, y1)]  # ... and all of each line
        # each line has the box from just under the line above to just under itself: all of it, the tip of a letter
        # that hangs alone too. (Not from half-way: what stands tall in a line is to be in its own share)
        self.rows, self.n = rows, len(rows)
        self.meets = [y0] + [min(above[1] + 1, below[0]) for above, below in zip(inks, inks[1:])] + [y1]
        self.way, self.pitch, self.m = None, 0.0, self.n
        # how the box has grown: by whole lines, upwards (its bottom edge stayed) or downwards (its top edge stayed).
        # Then a line's height is known exactly (the growth, by the number of lines it is), and with it where every
        # line is: the rows of text only show where the letters are (a line without tall letters begins lower, a line
        # may be empty)
        up, down = core[1] - y0, y1 - core[3]
        grown = up if up > 2 and abs(down) <= 2 else down if down > 2 and abs(up) <= 2 else 0
        if grown and len(rows) > 1:
            tallest = max(bottom - top for top, bottom in rows)
            for more in range(int(grown // (1.08 * tallest)), 0, -1):  # by as many lines as the growth has room for, or fewer
                pitch = grown / more
                places = [round((top - rows[0][0]) / pitch) for top, _ in rows]  # which line each row of text is
                count = places[-1] + 1
                if places != sorted(set(places)) or more >= count:
                    continue
                first = None
                for spans in (inks, rows):  # every line in a share of its own: all of it if that can be, else what is plainly text
                    low = max(bottom - (place + 1) * pitch for (_, bottom), place in zip(spans, places))
                    high = min(top - place * pitch for (top, _), place in zip(spans, places))
                    if low <= high + 2:
                        first = min(high, low + 1)     # where the first line begins: each line ends just under its letters
                        break
                if first is not None:
                    self.way, self.pitch, self.n, self.m = "up" if up > 2 else "down", pitch, count, count - more
                    self.meets = [round(first + j * pitch) for j in range(count + 1)]
                    self.rows = [rows[places.index(j)] if j in places else None for j in range(count)]
                    break
        self.total, self.last, self.hidden = self.n, self.clean, 0  # (nothing of the text is out of sight, until it is found otherwise)
        if long and self.way and self.n != long.full:
            # (the lines the box's growth tells of are not the lines its text is found to have: nothing is made of the views)
            self.pages = self.pages[-1:]
            return self._lay_out()
        if long and not self.way:  # a box as tall as it was: its lines are where the text's are (an empty one is a line too)
            self.n = self.m = long.full
            self.meets = [y0] + [min(y1, max(y0, y0 + round(long.first + j * long.pitch))) for j in range(1, long.full)] + [y1]
            by_line = {int(((top + bottom) / 2 - y0 - long.first) // long.pitch): (top, bottom) for top, bottom in rows}
            self.rows = [by_line.get(j) for j in range(long.full)]
        self._lay_beside(grown if self.way else 0)
        n, rows = self.n, [row for row in self.rows if row]
        # where the old text stood, as far as that is in the box now: all of the box as it was, to its very edges (it
        # may fit its text closely on every side), while the box is as it was or has grown by lines. In a box that has
        # changed in some way of its own, not what was at its old edges
        cx0, cy0, cx1, cy1 = core
        edge = 0 if self.way or core == self.at else inset
        self.stood = (max(cx0, x0) + edge, max(cy0, y0) + edge, min(cx1, x1) - edge, min(cy1, y1) - edge)
        self.across = {y0 + y for y in rows_across(inside, inset)}  # the rows of the box's own border, above and below
        blank = Image.new("L", (self.width, self.height), 0)
        self.new = blank.copy()  # where the light may fall on the new text (as it is in the end)
        self.new.paste(letters(text, self.scale, (left, right - bar)), self.at[:2])
        line = sorted(bottom - top for top, bottom in rows)[len(rows) // 2]
        self.ahead, self.soft = max(2, round(self.AHEAD * line)), max(12, round(self.SOFT * line))
        steps = [i / (self.soft - 1) for i in range(self.soft)]
        self.going = Image.new("L", (self.soft, 1))  # how much of the old text is still there, ahead of the typing
        self.going.putdata([round(255 * k * k * (3 - 2 * k)) for k in steps])
        self.made = {}
        self.lines, way = [], 0
        for j in range(1, n + 1):
            top, bottom = self._band(j, n)
            edge = inset if bottom - top > 2 * inset else 0
            ends = text_end(now.crop((x0, top, xt, bottom)), edge)
            if j <= self.m:  # the old text of the line the typing goes over, in the box as it was
                top, bottom = self._band(j, self.m)
                ends = max(ends, text_end(self._rest(self.m).crop((x0, top, xt, bottom)), edge))
            reach = min(x1, x0 + max(ends, inset) + room)
            self.lines.append([way, reach, x0])
            way += reach - x0 + self.comes
        if long:
            # the lines that are out of sight when the text is at its top: they come in at the bottom of the box, one
            # after the other, from the picture of all the text. The last of them is the last line as the box shows it
            # in the end, and the caret is there
            self.tall, self.still, self.hidden, self.total, self.last = long.tall, long.still, long.down, long.count, long.last
            self.line_first, self.line_pitch = long.first, long.pitch
            self.new_tall = Image.new("L", long.tall.size, 0)
            self.new_tall.paste(letters(long.tall.crop((0, 0, xt - x0, long.tall.height)), self.scale, (left, right - bar)), (0, 0))
            for j in range(n + 1, self.total + 1):
                top, bottom = round(long.first + (j - 1) * long.pitch), round(long.first + j * long.pitch)
                ends = text_end(long.tall.crop((0, top, xt - x0, bottom)), inset if bottom - top > 2 * inset else 0)
                reach = min(x1, x0 + max(ends, inset) + room)
                self.lines.append([way, reach, x0])
                way += reach - x0 + self.comes
            stroke, n, rows = long.stroke, self.total, rows + [long.row]
        # the top of the caret, where it reaches up out of the last line's share of the box: it is kept out of sight
        # until the typing gets to it (the line above is typed, and seen, long before). Where it is: as found; when
        # it is not to be seen (it blinks, and may come on at any moment), after the last letter and as high as a
        # caret reaches. What is shown there meanwhile is the screen without it
        self.hold = None
        top, bottom = self._band(n, n)
        if n > 1 and rows:
            if stroke:
                held = (x0 + stroke[0] - 1, y0 + stroke[1] - 1, x0 + stroke[2] + 1, top)
            else:
                ends = text_end(self.last.crop((x0, top, xt, bottom)), inset if bottom - top > 2 * inset else 0)
                tall = rows[-1][1] - rows[-1][0]
                held = (x0 + ends - 1, rows[-1][0] - round(0.5 * tall), x0 + ends + max(4, round(0.4 * tall)), top) if ends else None
            held = held and (max(x0, held[0]), max(y0, held[1]), min(x1, held[2]), held[3])
            if held and held[2] > held[0] and held[3] > held[1]:
                self.hold = (held, self.last.crop(held).convert("RGBA"))
        return way + self.tail

    def _lay_beside(self, grown):
        """What the growing of the box did within the layer, and what of the layer is the box's. (The layer lies over
        the frame the box stands in, which may be wider than the box, with buttons at either end, and grows with it;
        and over the room above and below that the frame may grow into.) Told for each column by the window as it
        was and as it now is:
        - from some row on, what is there moved with the box's edge, by as much as the box grew: the frame's own
          edge, and what is beyond it if its program sent that along. Such columns are in self.runs, [(left, right,
          row, how far down the frame's edge reaches, what floated above it)], and are drawn at every stage as the
          frame then is: see _beside. The box's own columns are always among them;
        - beside the frame, nothing, or something that is not the frame's (it is changing by itself; something lies
          over the window there; it went along with what was beyond the frame): the screen is let through.
        Rows are counted from the side the box grew to: for a box that grew downwards, from the bottom of the layer.
        self.shade: the columns in which the layer holds anything back while the box is still growing (None: all).
        self.first: the row from which on it does: further from the box than that, the screen itself is seen."""
        w, h = self.width, self.height
        x0, y0, x1, y1 = self.at
        self.runs, self.shade, self.turned, self.edge, self.shift, self.near = [], None, self.was, y0, grown, 0
        self.above = None  # what became of what is above the box: the frame grew "over" it, or it went up "under" what stays
        self.ground = self.paper  # the paper of what is above the box
        self.first = 0     # the row from which on the layer is the box's (see below): further from the box, the screen itself
        columns = [x0 <= x < x1 for x in range(w)]  # the columns the layer draws in while the box grows: the box's own,
        if grown:
            turn = (lambda im: im.transpose(Image.FLIP_TOP_BOTTOM)) if self.way == "down" else (lambda im: im)
            mine = self.before is not None and self.before.size == (w, h)
            before, now, self.turned = turn(self.before.convert("RGB") if mine else self.was), turn(self.now), turn(self.was)
            self.edge = edge = h - y1 if self.way == "down" else y0  # where the box begins now, on the side it grew to

            def marks(one, other, more=10):  # for each pixel: is it another in the one picture than in the other?
                bands = ImageChops.difference(one, other).split()
                return ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2]).point(lambda v: 255 if v > more else 0).tobytes()

            # (two pictures the window drew of itself are alike to the last shade where nothing changed: the faintest
            # change counts, the soft shade a frame casts round itself as well. A picture of the screen against one
            # the window drew: only what is plainly different)
            faint = 2 if mine else 10
            stayed = marks(now, before, faint)
            plain = marks(now, before, 12) if faint < 12 else stayed  # where it is plainly another (not a soft shade come or gone)
            covered = marks(self.turned, before) if mine else None  # where something else lies over the window
            # further from the box than this row, nothing in a column has changed (None: nothing has changed in it at
            # all, or something lies over the window there)
            firsts = [stayed[x::w].find(b"\xff") for x in range(w)]
            # (lying over the window: a note, another window. Not a little thing that turns by itself and is another
            # in two pictures taken a moment apart)
            much = max(24, round(1.2 * self.pitch))
            firsts = [None if first < 0 or (covered and covered[x::w].count(b"\xff") >= much) else first for x, first in enumerate(firsts)]

            reach = max(8, round(0.6 * self.pitch))
            # (what hangs from the frame's edge beside the box, the round of a corner, reaches further down than
            # where the box begins: the columns are looked at that much further)
            deep = max(edge, min(edge + round(2 * self.pitch) + 8, h - grown - reach))

            def rows(by):
                """For each column, from which row on what is there moved with the box's edge, if the edge moved
                `by` pixels: 0 all of it, None: it neither moved like that nor stayed (or nothing can be told)."""
                moved = marks(now.crop((0, 0, w, deep)), before.crop((0, by, w, deep + by)), faint) if deep > 0 else bytes(0)
                found = []
                for x, first in enumerate(firsts):
                    row = None
                    if first is not None:
                        # nearer to the box than `low`, everything is as if it had moved with the box. Where both can
                        # be (plain paper): what is not known to have moved, stayed; unless all the column moved
                        low, high = moved[x::w][:edge].rfind(b"\xff") + 1, min(first, edge)
                        row = 0 if not low else high if low <= high else None
                    found.append(row)
                return found, moved

            # how far the edge of the frame moved is measured: mostly as far as the box grew, but a box that has
            # reached its greatest height has its first line in sight cut close, and its frame moved a little less.
            # It is the distance by which the most columns are accounted for
            tried = [by for by in sorted(range(max(1, grown - reach), grown + reach + 1), key=lambda by: abs(by - grown)) if deep + by <= h]
            best = max(((sum(row is not None for row in found), -abs(by - grown), by, found, moved) for by in tried for found, moved in [rows(by)]),
                       default=(0, 0, grown, [None] * w, bytes(0)))
            self.shift, found, moved = best[2], best[3], best[4]
            few = max(6, round(1.5 * self.pitch))

            def against(x, row):  # how much in a column is not as it should be, if it moved from that row on
                return stayed[x::w][:row].count(b"\xff") + moved[x::w][row:edge].count(b"\xff")

            # what most columns say goes for the others too, unless they plainly say otherwise. What is above a frame
            # is one thing: it was pushed up, all of it, or it stayed, all of it. A column of which nothing can be
            # told (plain paper where the frame now is: what was there is covered by it) is not taken to have moved
            # while its neighbours stayed; nor is one in which a little is not as it should be (a wheel that turns by
            # itself, the soft pixels of a round corner) treated in a way of its own
            changed = [x for x, first in enumerate(firsts) if first is not None]
            # ... and it is one of two things. Where what is above stayed, the frame grew over it: the rows that moved
            # are the frame's own top, a few rows next to the box. Or what is above went up with the frame, under
            # something that stays (the talk of a chat program under the bar at the top of its window): then many
            # rows moved, from the row under that bar on, and that row is the same for all of them
            self.near = near = max(24, round(1.2 * self.pitch))
            over = [found[x] for x in changed if found[x] and edge - found[x] <= near]
            under = [moved[x::w][:edge].rfind(b"\xff") + 1 for x in changed if found[x] and edge - found[x] > near] if moved else []
            most = None
            if len(under) > len(over):
                most, self.above = max(set(under), key=under.count), "under"
            elif over and len(over) >= max(8, len(changed) // 4):
                most, self.above = max(set(over), key=over.count), "over"
            def fits_best(x):
                """The row from which a column is best taken to have moved, and how much is against that:
                (how much, row)."""
                here, there = stayed[x::w][:edge], moved[x::w][:edge]
                wrong = least = there.count(b"\xff")
                row = 0
                for r in range(1, edge + 1):
                    wrong += (here[r - 1] == 255) - (there[r - 1] == 255)
                    if wrong <= least and not least <= 2:
                        least, row = wrong, r
                return least, row

            nearly = max(3, near // 4)
            for x in changed if moved else ():
                own = found[x]
                if most and own != most:
                    if self.above == "under" or own == 0 or (own and abs(own - most) <= nearly):
                        # where all that is above went up under something that stays, every column that fits goes
                        # by the one row under that (each by itself only knows a row somewhere below it). Else: a
                        # column of which nothing can be told, or that says nearly the same as most
                        if against(x, most) <= few:
                            found[x] = most
                            continue
                if own is None:
                    # it does not fit as it stands (a wheel that turns by itself; or something that floats just above
                    # the frame and goes up with it, a button, with the talk showing between the two): the row with
                    # the least against it. What most columns say only if that is about as good
                    # (a soft shade come or gone, that of something floating there, is not held against it)
                    least, row = fits_best(x)
                    if most and plain[x::w][:most].count(b"\xff") + moved[x::w][most:edge].count(b"\xff") <= min(few, least + 3):
                        found[x] = most
                    elif least <= few:
                        found[x] = row
            # what floats just above the frame and goes up with it (a button to go to the end of the talk), where the
            # talk itself stays: such a column has three parts. The button went up with the frame; the talk between it
            # and the frame stayed; the frame's own top went up. floats: for such a column, the rows the button is in
            floats = {}
            if moved and most and self.above == "over":
                # (the thing itself, as far as its outline goes: what is drawn strongly there now and was not before.
                # Not the soft shade it casts round itself on the talk, which stays with the talk: a line of the talk
                # under that shade is not carried along. A button is paper inside its outline: all between the first
                # and the last strong row of a column is the button)
                # It is near the frame, and by and large the same where it now is as where it stood before (its outline
                # may lie on a letter in the one place and on paper in the other, and then is not quite the same there:
                # a thing that merely changes by itself, a wheel that turns, is nothing like what stood further down)
                strong = marks(now, before, 30)
                unlike = marks(now.crop((0, 0, w, most)), before.crop((0, self.shift, w, most + self.shift)), 40) if most + self.shift <= h else None
                for x in changed if unlike else ():
                    here = strong[x::w][max(0, most - 6 * max(1, round(self.pitch))):most]
                    first_row, last_row = here.find(b"\xff"), here.rfind(b"\xff") + 1
                    if first_row >= 0 and last_row - first_row >= 5:
                        first_row, last_row = first_row + most - len(here), last_row + most - len(here)
                        if unlike[x::w][first_row:last_row].count(b"\xff") <= (last_row - first_row) // 4:
                            found[x], floats[x] = most, (first_row, last_row)
                # (a round button is only a pixel or two tall at its very ends: the columns next to those found are
                # the button's as well)
                for x, there in list(floats.items()):
                    for beside in range(max(0, x - max(2, round(2 * self.scale))), min(w, x + max(2, round(2 * self.scale)) + 1)):
                        if found[beside] == most:
                            floats.setdefault(beside, there)
                # What is beyond the frame is the screen's own business. Whatever else its program did up there (a
                # button that was not there before now stands above the grown frame) makes a column of the frame
                # nothing else: where the frame's own top is as if it had moved, it is the frame, grown over what
                # stays, like its neighbours
                for x in changed:
                    if found[x] is None and moved[x::w][most:edge].count(b"\xff") <= few:
                        found[x] = most
            # (what was behind the button where it stood is not known: plain paper is shown there, see _beside)
            above = self.turned.crop((x0, 0, x1, max(1, edge)))
            self.ground = max(above.getcolors(above.width * above.height), key=lambda one: one[0])[1]
            # The layer is the box's and nothing else's: the frame the box stands in, as tall as it is in the end,
            # and the soft shade that frame casts round itself. All that is further from the box than self.first is
            # the screen itself, at every moment: whatever the program did there when the box grew (sent what was
            # said so far up, all at once; put a button above the grown frame) is its own doing and is simply seen.
            # Where the frame grew over what stays, that is the first row in which anything changed. Else it is
            # where the frame is found to begin now, and as much further as its shade reaches at its sides
            frame = frame_round(self.now, self.own, self.scale)
            framed = frame != tuple(self.own)
            if self.above == "over":
                self.first = most
            else:
                far, soft = (h - frame[3] if self.way == "down" else frame[1]), 0
                for x, step in ((frame[0] - 1, -1), (frame[2], 1)) if framed else ():
                    count = 0
                    while 0 <= x < w and stayed[x::w][far:far + self.shift].find(b"\xff") >= 0 and plain[x::w].find(b"\xff") < 0:
                        count, x = count + 1, x + step
                    soft = max(soft, count)
                self.first = max(0, min(far - (soft + round(4 * self.scale) if soft else 0), edge))
            run = None
            for x in range(w):
                row, cut = found[x], edge
                if columns[x]:
                    row = row or 0  # (the box's own: when nothing can be told, all of it is taken to have moved)
                elif row is None:
                    run = None
                    continue
                elif framed and not frame[0] <= x < frame[2] and plain[x::w].find(b"\xff") >= 0:
                    run = None  # (beside the frame, and not the shade it casts: something else, and not the layer's)
                    continue
                elif moved:
                    # beside the box: how far down the column goes on being as if it had moved with the frame's edge
                    # (two rows running that are not, end it: a soft pixel alone does not)
                    below = moved[x::w][edge:deep]
                    cut = next((edge + i for i in range(len(below)) if below[i] and (below[i + 1:i + 2] == b"\xff" or i + 1 == len(below))), deep)
                columns[x] = True  # ... and those beside it in which something moved with it
                if run and run[2:] == [row, cut, floats.get(x)]:
                    run[1] = x + 1
                else:
                    run = [x, x + 1, row, cut, floats.get(x)]
                    self.runs.append(run)
        if not all(columns):
            strip = Image.new("L", (w, 1))
            strip.putdata([255 if held else 0 for held in columns])
            self.shade = strip.resize((w, h))

    def _beside(self, s):
        """The frame the box stands in while the box is s lines tall, with nothing done yet to the box itself: the
        screen as it now is, and in the columns of self.runs, from the row self.first on, what belongs to this stage.
        (Nearer to the layer's edge than that row the layer shows nothing: see _whole.) The frame's own edge stands
        as much nearer to where it was as the box has still to grow. The room between where the frame begins in the
        end and where it begins at this stage:
        - where the frame grows over what stays: what was there, until the frame has grown over it;
        - where what was beyond the frame has gone with it (the program sent it up, all at once): plain paper.
        While the box is as tall as it was, the frame is as it was."""
        out = self.clean.copy()
        if not self.runs:
            return out
        turned = self.way == "down"
        if turned:
            out = out.transpose(Image.FLIP_TOP_BOTTOM)
        whole, edge, was, first = self.shift, self.edge, self.turned, self.first   # how far the frame's edge moves in all,
        to_come = self._to_come(s)                                                # ... and how far it has still to go at this stage
        for left, right, row, cut, floats in self.runs:  # (cut: how far down what hangs from the frame's edge reaches)
            if s == self.m:
                out.paste(was.crop((left, 0, right, self.height)), (left, 0))
            # (one way for all of the frame's columns: a column that by itself looks as if the frame had grown over what
            # stays there, while the rest went up, is a line of the talk changing by itself. Taken its own way, a piece
            # of an old letter was left standing in the room)
            if row and self.above == "over":
                if s != self.m:
                    out.paste(was.crop((left, 0, right, row + to_come)), (left, 0))
                    out.paste(was.crop((left, row + whole, right, cut + whole)), (left, row + to_come))
                if floats:
                    # something floated above the frame here (a button): its program has put it above the grown frame,
                    # where it is seen, the real one. Where it stood, as far as the frame has not grown over that yet:
                    # plain paper (what was behind it is not known)
                    top, bottom = max(first, floats[0] + whole), min(floats[1] + whole, row + to_come)
                    if bottom > top:
                        out.paste(self.ground, (left, top, right, bottom))
            else:
                if s != self.m:
                    out.paste(was.crop((left, first + whole, right, cut + whole)), (left, first + to_come))
                if to_come > 0:
                    out.paste(self.ground, (left, first, right, first + to_come))
        return out.transpose(Image.FLIP_TOP_BOTTOM) if turned else out

    def _to_come(self, s):
        """How far the edge of the frame has still to move while the box is s lines tall: in step with the lines."""
        return self.shift - round(self.shift * (s - self.m) / max(1, self.n - self.m))

    # --- the box at each stage: s lines tall ---
    def _down(self, s):
        """How far below their place in the end the lines stand while the box is s lines tall (it grows upwards)."""
        return round((self.n - s) * self.pitch) if self.way == "up" and s < self.n else 0

    def _off(self, s):
        """How many rows of the text are out of sight above the box when its line s has just come in at the bottom
        (s lines of it are written, more than the box shows): a line more with each line, and in the end as many as
        there are."""
        return min(self.hidden, max(0, round(self.hidden - (self.total - s) * self.line_pitch))) if s > self.n else 0

    def _band(self, j, s):
        """Where line j is while the box is s lines tall: (top, bottom) of its share of the box. With s more than the
        box shows: while line s is its last (the lines above have gone up, the first of them out of sight)."""
        if s > self.n:
            y, off = self.at[1], self._off(s)
            return y + round(self.line_first + (j - 1) * self.line_pitch) - off, y + round(self.line_first + j * self.line_pitch) - off
        down = self._down(s)
        return self.meets[j - 1] + down, self.meets[j] + down

    def _page(self, s):
        """The layer when the box shows the text down to its line s and no further (more lines than it shows have
        been written, and the first are out of sight): the screen as it is in the end, and in the box, between the
        rows that stay, that part of the picture of all the text."""
        if ("page", s) not in self.made:
            x0, y0, x1, y1 = self.at
            (r0, r1), off = self.still, self._off(s)
            out = self.last.copy()
            out.paste(self.tall.crop((0, off + r0, self.xt - x0, off + r1)), (x0, y0 + r0))
            under = self._band(s, s)[1]
            if s < self.total and under < y0 + r1:  # (what is under its last line is not written yet)
                out.paste(self.paper, (self.left, max(y0 + r0, under), self.right, y0 + r1))
            self.made["page", s] = out
        return self.made["page", s]

    def _stage(self, s):
        """The layer while the box is s lines tall, those lines written: put together from the screen as it was and
        as it now is. (At n lines it is the screen as it now is.) The caret is in none of it."""
        if s >= self.total:
            return self.last
        if s > self.n:
            return self._page(s)
        if s == self.n or not self.way:
            return self.clean
        if ("stage", s) not in self.made:
            h = self.height
            x0, y0, x1, y1 = self.at
            out = self._beside(s)  # what is beyond the box on the side it grows to, and beside it, as it is at this stage
            if self.way == "up":
                down = self._down(s)
                if self._to_come(s) < down:  # (the frame's edge is nearer than the lines: plain paper between them)
                    out.paste(self.paper, (self.left, y0 + self._to_come(s), self.right, y0 + down))
                out.paste(self.clean.crop((x0, y0, x1, self.meets[s])), (x0, y0 + down))    # the box's first s lines, as far down as they then stand,
                out.paste(self.clean.crop((x0, self.meets[s] + down, x1, h)), (x0, self.meets[s] + down))  # ... and what is under them, as it is
                rows, edges = (self.own[1] + down, self.own[3]), self.across | {y + down for y in self.across}
            else:
                below = self.meets[s]
                out.paste(self.clean.crop((x0, 0, x1, below)), (x0, 0))                     # the box's first s lines, where they are,
                out.paste(self.clean.crop((x0, self.meets[self.n], x1, y1)), (x0, below))   # ... and under them what is under its last line
                under = below + y1 - self.meets[self.n]
                if under < y1 - self._to_come(s):  # (the frame's edge is nearer than that: plain paper between them)
                    out.paste(self.paper, (self.left, under, self.right, y1 - self._to_come(s)))
                rows, edges = (self.own[1], under - self.spill), self.across | {y + below - self.meets[self.n] for y in self.across}
            # a bar to scroll the text by is not there yet: a box shows one only when it holds more than it shows, and
            # this one is still growing. (Its knob, shown from the start, would stand in a box that is not yet full.)
            # Its columns are as they were in the box before; the box's own border across them stays
            for left, right, tones in self.bars:
                y = rows[0]
                while y < rows[1]:
                    end = y
                    while end < rows[1] and end not in edges:
                        end += 1
                    if end > y:
                        out.paste(tones.resize((right - left, end - y)), (left, y))
                    y = end + 1
            self.made["stage", s] = out
        return self.made["stage", s]

    def _empty(self, s):
        """The same with nothing written in its lines."""
        if ("empty", s) not in self.made:
            out, down = self._stage(s).copy(), self._down(s)
            x0, y0, x1, y1 = self.at
            for j in range(1, s + 1) if s <= self.n else (s,):  # (with more lines than the box shows: the one that has just come in)
                # all of a line's share of the box, to the very top and bottom of it and to its sides (a box may fit its
                # letters closely, and the caret stands taller than they); only the box's own border is left as it is
                top, bottom = self._band(j, s)
                y, bottom = max(top, y0 + down), min(bottom, y1)
                while y < bottom:
                    end = y
                    while end < bottom and end - down not in self.across:
                        end += 1
                    if end > y:
                        out.paste(self.paper, (self.left, y, self.right, end))
                    y = end + 1
            self.made["empty", s] = out
        return self.made["empty", s]

    def _rest(self, s):
        """... and with the old text in them, where the typing has not got to: it is there while the box is as tall as
        it was."""
        if s != self.m:
            return self._empty(s)
        if ("rest", s) not in self.made:
            out = self._empty(s).copy()
            if self.stood[2] > self.stood[0] and self.stood[3] > self.stood[1]:
                out.paste(self.was.crop(self.stood), self.stood[:2])
            self.made["rest", s] = out
        return self.made["rest", s]

    def _whole(self, s, line):
        """All the layer when the box becomes s lines tall and `line` is the one being typed: above that line as it is
        at this stage, from it on what the typing has not got to. When the box is as tall as it will be, the layer
        holds back only that; everything else is the screen itself."""
        top = self._band(line, s)[0]
        x0, _, x1, y1 = self.at
        out = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        if s < self.n:
            # (held back only where this stage is not the screen as it is, and only what is the box's: from where the
            # frame begins in the end down to the end of the box when it grows upwards; from the line being typed on
            # down to where the frame ends in the end when it grows downwards)
            there = self._rest(s).copy()
            there.paste(self._stage(s).crop((0, 0, self.width, top)), (0, 0))
            span = (0, min(self.first, y1 - 1), self.width, y1) if self.way == "up" else (0, top, self.width, max(top + 1, self.height - self.first))
            if self.shade is None:
                out.paste(there.crop(span), span[:2])
            else:  # (beside the box only where something moved with it)
                out.paste(there.crop(span), span[:2], self.shade.crop(span))
        elif s < self.total:
            # (as tall as it gets, with lines of its text still to come that are out of sight: what the box shows
            # meanwhile is not what is on the screen. The box is held back, all of it, and nothing else)
            # (... as far as its text goes: a bar it scrolls by is its program's own, and is seen as that draws it)
            there = self._rest(s).copy()
            there.paste(self._stage(s).crop((0, 0, self.width, top)), (0, 0))
            held = (x0, self.at[1], self.xt, y1)
            out.paste(there.crop(held), held[:2])
        else:
            out.paste(self._rest(s).crop((x0, top, self.xt, y1)), (x0, top))
            if self.hold and line == self.total:  # (what is above the last line is the screen itself: all but the top of the caret)
                out.paste(self.hold[1], self.hold[0][:2])
        return out

    def _strip(self, j, s, at, a, b):
        """Columns a..b of line j while the box is s lines tall and the typing on that line is at `at`: the new letters
        behind it, coming out; clear paper just ahead of it; the old text fading out ahead of that; the light on the
        new letters."""
        top, bottom = self._band(j, s)
        height, part = bottom - top, (a, top, b, bottom)
        out_so_far = Image.new("L", (b - a, height), 0)        # how much of the new text is out
        if at - self.comes > a:
            out_so_far.paste(255, (0, 0, min(b, at - self.comes) - a, height))
        out_so_far.paste(self.coming.resize((self.comes, height)), (at - self.comes - a, 0))
        still = Image.new("L", (b - a, height), 0)             # how much of the old text is still there
        if at + self.ahead + self.soft < b:
            still.paste(255, (max(0, at + self.ahead + self.soft - a), 0, b - a, height))
        still.paste(self.going.resize((self.soft, height)), (at + self.ahead - a, 0))
        ahead = Image.composite(self._rest(s).crop(part), self._empty(s).crop(part), still)
        if s < self.total:
            piece = Image.composite(self._stage(s).crop(part), ahead, out_so_far).convert("RGBA")
        else:  # (the new text is the real one, beneath the layer)
            piece = ahead.convert("RGBA")
            piece.putalpha(ImageChops.invert(out_so_far))
        light = Image.new("L", (b - a, height), 0)
        light.paste(self.trail.resize((self.tail, height)), (at - self.tail - a, 0))
        reach = self.lines[j - 1][1]
        if reach < b:
            light.paste(0, (max(0, reach - a), 0, b - a, height))  # (no light over the empty rest of the line)
        if s > self.n:  # (a line that came in from below: its letters are in the picture of all the text)
            x, y = self.at[0], self.at[1] - self._off(s)
            letters_there = self.new_tall.crop((a - x, top - y, b - x, bottom - y))
        else:
            down = self._down(s)
            letters_there = self.new.crop((a, top - down, b, bottom - down))
        glow = Image.new("RGBA", (b - a, height), self.tint + (0,))
        glow.putalpha(ImageChops.multiply(light, letters_there))
        out = Image.alpha_composite(piece, glow)
        if self.hold and s == self.total:
            # where the top of the caret is kept out of sight, the screen is not seen through the layer: what is seen
            # there instead is the screen without the caret
            hx0, hy0, hx1, hy1 = self.hold[0]
            ix0, iy0, ix1, iy1 = max(a, hx0), max(top, hy0), min(b, hx1), min(bottom, hy1)
            if ix1 > ix0 and iy1 > iy0:
                under = self.hold[1].crop((ix0 - hx0, iy0 - hy0, ix1 - hx0, iy1 - hy0))
                over = out.crop((ix0 - a, iy0 - top, ix1 - a, iy1 - top))
                out.paste(Image.alpha_composite(under, over), (ix0 - a, iy0 - top))
        return out

    def _box_changed(self, look):
        """Does a look at the screen show another text in the box than the layer's picture has? (Where the box was:
        what is round it may be changing by itself all the while. More than a caret coming on or going off.)"""
        if self.before is not None and self.before.size == (self.width, self.height):
            shown = self.before.convert("RGB")  # (the window as it drew itself then: like for like)
        else:
            shown = self.picture.convert("RGB")
        part = self._within(self.core) or (0, 0, self.width, self.height)
        marks = ImageChops.difference(look.crop(part), shown.crop(part)).convert("L").point(lambda v: 255 if v > 10 else 0)
        return marks.histogram()[255] > round(60 * self.scale * self.scale)

    def _get_ready(self, told, updates):
        """Between the new text going in and the typing setting off (told: go() has been said, and its time has
        come). The program takes a moment to draw the new text, and what it draws may go on changing for a while; it
        is looked at once each time this is asked. Returns True when the typing may set off: the layer is laid out
        by the screen as it stands still (or by what it was given: see go()).
        Until then the old picture is not left lying over everything: from the first look that shows the new text,
        the layer is laid out by that, for the time being, and shows the box as it is before the typing and nothing
        else (in `updates`)."""
        if told and self.pages:  # (all it needs was handed to it: the screen is not looked at)
            self.distance = self._lay_out()
            return True
        if self.early is not None and not told:
            return False  # (shown as it is before the typing; the caller has yet to say go)
        look = self._as_layer(self.under())
        late = time.perf_counter() > self.landed_at + self.SETTLE  # (a text replaced by the very same text changes nothing)
        if self.early is None:
            if not late and not self._box_changed(look):
                time.sleep(0.03)
                return False
            self.distance = self._lay_out(look)
            self.early, self.looks = look, [look]
            updates.append((0, 0, self.width, self.height, layered.premultiplied_bgra(self._whole(self.m, 1))))
            self.shown_early.set()
            return False
        # (standing still: as it was at the two looks before. But for something small that goes on changing by itself,
        # a wheel that turns, a clock: it never stands still, and the layer may lie over all of a window)
        little = max(400, self.width * self.height // 400)
        still = len(self.looks) >= 2 and all(
            ImageChops.difference(look, earlier).convert("L").point(lambda v: 255 if v > 10 else 0).histogram()[255] <= little for earlier in self.looks[-2:])
        self.looks = self.looks[-1:] + [look]
        if not still and not late:
            time.sleep(0.03)
            return False
        if ImageChops.difference(look, self.early).getbbox() is not None:
            self.distance = self._lay_out(look)  # (it went on changing after that first look: by how it stands now)
        return True

    def draw(self, now):
        if self.simple:
            return Cover.draw(self, now)
        updates = []
        if not self.laid:
            updates.append((0, 0, self.width, self.height, layered.premultiplied_bgra(self.picture)))
            self.laid = True
        if self.go_at is None and now - self.start > self.WAIT:
            self.go_at = now
        if not self.typing:
            told = self.go_at is not None and now >= self.go_at
            if not told and self.landed_at is None:
                return 1.0, updates
            try:
                ready = self._get_ready(told, updates)
            except Exception as e:  # the screen cannot be read: the old picture is taken away across the whole of it, with no light
                log.warning("Convert: what is under the picture of the box could not be read (%s)", type(e).__name__)
                self.simple, self.lines = True, None
                if told:
                    self.go_at = now
                more = Cover.draw(self, now)
                return more and (more[0], updates + more[1])
            finally:
                self.shown_early.set()  # (nobody waits for it any longer than this)
            if not ready:
                return 1.0, updates
            self.typing, self.go_at, self.stage = True, now, None  # (however long that took, the typing is played in full)
            longest = min(self.MOST, self.LONGEST + self.MORE * (self.total - 1))
            self.took = min(longest, max(self.SHORTEST, self.distance / (self.SPEED * self.scale)))
        p = max(0.0, (now - self.go_at) / self.took)
        if p >= 1:
            return None
        gone = self.distance * p * p * (3 - 2 * p)  # slow to set off, slow to arrive
        current = max(j for j, line in enumerate(self.lines, 1) if line[0] <= gone or j == 1)
        stage = min(self.total, max(self.m, current))
        x0, y0, x1, y1 = self.at
        if stage != self.stage:  # the typing has got to the end of a line and the box grows by one (or it sets off)
            self.stage = stage
            self.made = {key: picture for key, picture in self.made.items() if key[1] == stage}  # (the earlier stages are done with)
            updates.append((0, 0, self.width, self.height, layered.premultiplied_bgra(self._whole(stage, current))))
            for line in self.lines:
                line[2] = x0
        if self.hold and current == self.total and x0 + round(gone - self.lines[-1][0]) - self.comes >= self.hold[0][2]:
            hx0, hy0, hx1, hy1 = self.hold[0]  # the typing has got to the caret: its top is let out with the rest of it
            self.hold = None
            clear = Image.new("RGBA", (hx1 - hx0, hy1 - hy0), (0, 0, 0, 0))
            updates.append((hx0, hy0, hx1, hy1, layered.premultiplied_bgra(clear)))
        # (in a box that is as tall as it gets, the typing is drawn as far as the text goes and no further: a bar the box
        # scrolls by, at its right edge, is left to its program)
        edge = self.xt if stage >= self.n else x1
        for j, line in enumerate(self.lines[:current], 1):
            begins, reach, settled = line
            at = x0 + round(gone - begins)
            if settled >= edge:
                continue
            a, b = settled, min(edge, at + self.ahead + self.soft + 1)
            if b > a:
                top, bottom = self._band(j, stage)
                if stage > self.n and not y0 <= top < bottom <= y1:
                    line[2] = x1  # (a line that has gone up out of sight, or half out of it: nothing more is drawn of it)
                    continue
                updates.append((a, top, b, bottom, layered.premultiplied_bgra(self._strip(j, stage, at, a, b))))
                line[2] = max(a, min(edge, at - self.comes - self.tail - 2))
        return 1.0, updates


def _room(picture, old, new, scale):
    """By how many pixels the box in the picture may grow when `new` takes the place of `old` in it: 0 when it will
    need no more lines. A guess from the lengths of the two texts and the lines the old one takes, on the generous
    side: what it is for is covering that room before the new text goes in (see Look.replacing)."""
    inset = max(4, round(6 * scale))
    rows = text_rows(picture, inset)
    if not rows or not old or not new:
        return 0
    height = sorted(bottom - top for _, top, _, bottom in rows)[len(rows) // 2]
    pitch = (rows[-1][1] - rows[0][1]) / (len(rows) - 1) if len(rows) > 1 else height * 1.5

    def wide(text):  # in half-squares: a Chinese character takes two, a letter one
        return sum(2 if ord(c) >= 0x2E80 else 1 for c in text)

    in_a_line = max(8.0, (picture.width - 2 * inset) / (0.55 * height))
    lines = sum(max(1, math.ceil(wide(part) * 1.2 / in_a_line)) for part in new.split("\n"))
    more = lines - len(rows)
    return 0 if more <= 0 else min(round(420 * scale), round((more + 1) * pitch))


class Look:
    """What is laid over the input box in the course of one conversion; called from the conversion's own thread.

    Nothing here may stop a conversion: whatever goes wrong is logged, and the text is converted without the effect."""

    MOST_VIEWS = 4   # of a text that is more than its box shows: so many views of it, after the first, are looked at

    def __init__(self, session, scale):
        self.session, self.scale = session, scale
        self.cover = self.change = self.light = None
        self.veil = None    # (what lies over the box's text while the answer is put into it bit by bit)
        self._told = False
        self.everything = False  # does the result take the place of all the box holds? (see replacing)
        self.window = None  # the window the box is in (known when the result goes in),
        self.room = None    # ... and how much room the box had then above and below its lines (None: not known)
        self._told_front = False
        self.below = None   # the backmost of the program's own windows in front of the box's (see in_front): what is laid goes right below it

    def _seen(self, box):
        """Is there nothing in front of the box's window where box is (see in_front)? A picture taken there now would
        hold the window that is, and laid over the box it would go on showing it there after that window has gone:
        the little preview of a program that comes up while the mouse rests on it in the taskbar stood in the box,
        as it was, until the converted text had been typed past it. Nothing is laid then: the text goes in as it
        does where nothing can be laid. Only within the box's window: what is covered round the box may reach a few
        pixels out of it (see spill), and below a window that fills the screen the taskbar is there, which is always
        in front of it, and stays."""
        window = user32.GetForegroundWindow()  # (the box has the keyboard: its window is in front)
        inside = window_frame(window)
        if inside:
            box = (max(box[0], inside[0]), max(box[1], inside[1]), min(box[2], inside[2]), min(box[3], inside[3]))
            if box[2] <= box[0] or box[3] <= box[1]:
                return True
        mine = []
        other = in_front(window, box, mine)
        self.below = mine[0] if mine else None
        if other and not self._told_front:
            self._told_front = True
            kind = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(other, kind, 128)
            log.info("Convert: another window (of the kind %s) lies in front of the input box; nothing is laid over it", kind.value or "?")
        return not other

    def _made(self, kind, *args, **kwargs):
        """A layer of this kind, made with these, in its place from its first frame on: right below the program's own
        windows in front of the box's, when there are any (they are seen as they are, and nothing of the box is drawn
        over them: the translation laid over the place a screenshot was taken of, say), and otherwise in front of
        everything (see layered.LayeredAnimation.below)."""
        layer = kind.__new__(kind)
        layer.below = self.below  # (before the layer's own thread is started, which puts it in its place)
        layer.__init__(*args, **kwargs)
        return layer

    def waiting(self, place):
        """The text is taken and the answer is awaited: the light that passes over a screenshot while its translation
        is awaited passes over the text of the box. It goes out when the result goes in, and before that as soon as
        the box is no longer what it lights: the user goes elsewhere (place: where the keyboard is now), types, or
        the box moves."""
        try:
            import inputbox
            found = (self.cover.box, self.cover.picture.convert("RGB")) if self.cover else box_picture(self.session, self.scale)
            if not found or not self.cover and not self._seen(found[0]):
                return
            box, picture = found[:2]
            lines = [types.SimpleNamespace(box=(max(0, int(l) - box[0]), max(0, int(t) - box[1]),
                                                min(picture.width, int(r) + 1 - box[0]), min(picture.height, int(b) + 1 - box[1])))
                     for l, t, r, b in self.session.box_lines()]  # (the program gives them in fractions of a pixel)
            lines = [line for line in lines if line.box[2] - line.box[0] >= 4 and line.box[3] - line.box[1] >= 4]
            if not lines:  # the program does not say where its lines are: they are looked for in the picture
                lines = [types.SimpleNamespace(box=row) for row in text_rows(picture, max(4, round(6 * self.scale)))]
            if not lines:
                return
            light = self.light = self._made(waiting_fx.Shimmer, (box[0], box[1], box[2] - box[0], box[3] - box[1]), self.scale, halo=False)
            light.place(picture, lines)
            where = self.session.box_rect()

            def watch():
                looked = time.perf_counter()
                while light.alive and light.closing_at is None:
                    time.sleep(0.08)
                    moved = False
                    if time.perf_counter() - looked > 0.4:
                        looked, moved = time.perf_counter(), self.session.box_rect() != where
                    if inputbox.focus_place() != place or inputbox.keys_down() or moved:
                        light.close()
            threading.Thread(target=watch, name="light", daemon=True).start()
        except Exception:
            log.exception("Convert: the light could not be put over the input box")

    def _lights_out(self, at_once=False):
        """at_once: off the screen before this returns (a picture of the box is about to be taken)."""
        if self.light:
            if at_once and self.light.alive:
                self.light.close_now()
                time.sleep(0.04)
            else:
                self.light.close()

    def _lay(self, kind):
        try:
            found = box_picture(self.session, self.scale)
            if found and not self._seen(found[0]):
                return None
            if found:
                layer = self._made(kind, found[0], found[1], self.scale)
                layer.up()
                return layer
            if not self._told:
                self._told = True
                log.info("Convert: the input box does not say where it is on the screen, or is as big as a page; nothing is laid over it")
        except Exception:
            log.exception("Convert: the picture of the input box could not be laid over it")
        return None

    def taking(self):
        """The program is about to select everything in the box, to copy it: the box as it is now is laid over it."""
        self.cover = self._lay(Cover)

    def taken(self):
        """The text is taken and the program's selection is gone again: the picture goes."""
        if self.cover:
            self.cover.go(0.08)  # (the box is given a moment to draw itself without the selection)

    def replacing(self, old=None, new=None, everything=False):
        """The result is about to go in: the box with its old text is laid over it, and so is the room round it that
        the box may grow into when `new` takes the place of `old` (a box grows upwards or downwards, as its program
        has it: both are covered, and what else has changed there is let through as soon as the change sets off).
        everything: `old` is all the box holds, not a part of it that was selected."""
        self.everything = bool(everything)
        self._lights_out(at_once=True)
        try:
            found = box_picture(self.session, self.scale)
            if not found:
                if not self._told:
                    self._told = True
                    log.info("Convert: the input box does not say where it is on the screen, or is as big as a page; nothing is laid over it")
                return
            if not self._seen(found[0]):
                return
            box, picture, more = found  # (the box, and the little more above and below it that it is drawn on)
            lines = [l for l in self.session.box_lines() if l[2] - l[0] >= 1 and l[3] - l[1] >= 1]
            self.room = lines and (max(0.0, min(l[1] for l in lines) - (box[1] + more)), max(0.0, box[3] - more - max(l[3] for l in lines))) or None
            grow = _room(picture, old, new, self.scale)
            window = self.window = user32.GetForegroundWindow()  # (the box has the keyboard: its window is in front)
            x0, y0, x1, y1 = box
            before = None
            if grow:
                # a box that will grow. The layer is the box's and nothing else's: the frame the box stands in (it may
                # be wider than the box, with buttons at either end of it, and grows with the box), the soft shade that
                # frame casts, and the room the frame may grow into above and below. Nothing beside it, and no more
                # above and below than that: what else its program does when the box grows is the program's, and is
                # seen as it happens. (Within the window: not its own edge, which Windows draws, nor anything outside)
                box, seen, around = (x0, y0 - grow, x1, y1 + grow), None, None
                inside, edge = window_frame(window), max(1, round(2 * self.scale))
                inside = inside and (inside[0] + edge, inside[1] + edge, inside[2] - edge, inside[3] - edge)
                if inside and inside[0] <= x0 and x1 <= inside[2] and inside[1] < y1 and y0 < inside[3]:
                    shade, far = round(16 * self.scale), round(120 * self.scale) + grow + round(16 * self.scale)
                    around = (inside[0], max(inside[1], y0 - far), inside[2], min(inside[3], y1 + far))
                    try:
                        # the window as it draws itself, before the new text goes in: the frame is looked for in that
                        seen = window_part(window, around)
                        own = tuple(int(v) for v in (x0 - around[0], y0 + more - around[1], x1 - around[0], y1 - more - around[1]))
                        frame = frame_round(seen, own, self.scale)
                        if frame != own:
                            box = (frame[0] + around[0] - shade, min(y0, frame[1] + around[1] - shade) - grow,
                                   frame[2] + around[0] + shade, max(y1, frame[3] + around[1] + shade) + grow)
                    except OSError:
                        seen = None
                    box = (max(box[0], inside[0]), max(box[1], min(inside[1], y0)), min(box[2], inside[2]), min(box[3], max(inside[3], y1)))
            # the box's own rectangle in what is covered
            core = (x0 - box[0], y0 - box[1] + more, x1 - box[0], y1 - box[1] - more)
            if grow:
                if not self._seen(box):  # (the picture holds the room the box may grow into as well)
                    return
                picture = grab(box)
                try:
                    if seen and around[1] <= box[1] and box[3] <= around[3]:
                        before = seen.crop((box[0] - around[0], box[1] - around[1], box[2] - around[0], box[3] - around[1]))
                    else:
                        before = window_part(window, box)
                except OSError:
                    before = None
            covered = box
            layer = self._made(Change, box, picture, self.scale, core=core, under=lambda: window_part(window, covered), spill=more, before=before)
            layer.up()
            self.change = layer
        except Exception:
            log.exception("Convert: the picture of the input box could not be laid over it")

    def rising(self, job):
        """(See rise.py.) The answer is about to be put into the box bit by bit. The light goes out and a
        veil is laid over the box's text as it is now, and over the room the box may grow into (rise_fx.Veil): what
        is done to the box from here on is seen only as far as the typing has got. job: the rise.Rise that will put
        the answer in. Returns the veil; None when none can be laid (the box does not say where its lines are, or is
        as big as a page), and then nothing is put in this way."""
        self._lights_out(at_once=True)
        try:
            import rise
            import rise_fx
            state = self.session.box_state()
            lines = [l for l in (state[1] if state else []) if l[2] - l[0] >= 1 and l[3] - l[1] >= 1]
            rect = state[2] if state else None
            if not lines or not rect or rect[3] - rect[1] > MAX_HEIGHT * self.scale:
                log.info("Convert (rising): the box says %s lines of its text%s", len(lines) if state else "nothing of the",
                         ", and is %d pixels tall" % (rect[3] - rect[1]) if rect else ", and not where it is")
                return None
            pitch = lines[1][1] - lines[0][1] if len(lines) > 1 else lines[0][3] - lines[0][1] + 1
            if pitch < 6:
                log.info("Convert (rising): the box's lines are said to be %.1f pixels apart", pitch)
                return None
            room = int(pitch * rise.MOST_ROWS) + round(8 * self.scale)  # (the box may grow upwards or downwards, as its program has it)
            area = [int(min(rect[0], min(l[0] for l in lines))) - 2, int(min(rect[1], lines[0][1])) - room,
                    int(rect[2]) + 2, int(max(rect[3], lines[-1][3])) + room]
            inside = window_frame(user32.GetForegroundWindow())  # (within the window the box is in: nothing outside it)
            if inside:
                area = [max(area[0], inside[0]), max(area[1], inside[1]), min(area[2], inside[2]), min(area[3], inside[3])]
            if area[2] - area[0] < 8 or area[3] - area[1] < 8:
                log.info("Convert (rising): the box's text is said to be outside the window it is in")
                return None
            shown = rise_fx.bands(lines)  # (of the picture, the veil shows the box's lines as they were: a band for each)
            if not self._seen((area[0], max(area[1], int(shown[0][0])), area[2], min(area[3], math.ceil(shown[-1][1])))):
                return None
            old = grab(tuple(area))
            first = old.crop((0, max(0, int(lines[0][1]) - area[1]), old.width, max(1, int(lines[0][3]) - area[1])))
            paper = max(first.getcolors(first.width * first.height), key=lambda found: found[0])[1]  # the commonest colour where the text is
            veil = self._made(rise_fx.Veil, tuple(area), old, lines, job, paper, self.scale)
            veil.up()
            self.veil = veil
            return veil
        except Exception:
            log.exception("Convert: the veil could not be laid over the input box")
            return None

    def replaced(self):
        """The new text is in underneath: the old turns into it, line by line. The layer is told where the box is now
        (it may have grown): asked here, while the conversion can still ask."""
        if self.change:
            where = pages = back = None
            try:
                time.sleep(0.05)  # (a moment for the box to take its new size and draw the new text)
                r, box, window = self.session.box_rect(), self.change.box, self.window
                if r:
                    # (a box that now scrolls what is in it says it is as tall as all its text: only what is seen of it)
                    r = seen_part(r, self.session.box_lines(), lambda part: window_part(window, part), room=self.room)
                    where = (int(r[0]) - box[0], int(r[1]) - box[1], int(r[2]) - box[0], int(r[3]) - box[1])
                # (the layer need not go on showing the old picture round the box while a long text is looked through)
                self.change.landed(where)
                if r and self.everything:
                    pages, back = self._from_the_top(r, where)
            except Exception:
                log.exception("Convert: where the input box is now could not be asked")
            self.change.go(0.02, where=where, pages=pages)
            if back:
                self._back(*back)

    def _alike(self, one, other, part):
        """Are two looks at what is beneath the layer alike where the box is (part)? But for something small."""
        marks = ImageChops.difference(one.convert("RGB").crop(part), other.convert("RGB").crop(part)).convert("L").point(lambda v: 255 if v > 10 else 0)
        return marks.histogram()[255] <= max(40, (part[2] - part[0]) * (part[3] - part[1]) // 400)

    def _moved(self, earlier, part, patience=0.45):
        """What is beneath the layer once the box no longer shows what it showed (earlier) and has stopped changing:
        two looks alike. OSError when that does not come about."""
        end, seen = time.perf_counter() + patience, None
        while True:
            now = self.change.under()
            if seen is not None and not self._alike(now, earlier, part) and self._alike(now, seen, part):
                return now
            if time.perf_counter() > end:
                raise OSError("the box did not show another part of its text")
            seen = now
            time.sleep(0.02)

    def _from_the_top(self, seen, where):
        """A box that holds more than it shows (it has stopped growing, and scrolls) shows the end of the new text:
        the lines before that are out of sight above. So that the typing can be of all the text, from its first
        line, the box is sent to the top of its text, where nothing of that is seen (the layer lies over it), and
        then down a view at a time, and each is looked at. seen: where the box is on the screen, as far as it is
        seen; where: that within the layer. Returns ([(rows down, picture)], what sends it back): the last picture is
        the box as it is in the end; see Change.go, and _back, which is for when the layer has them. (None, None)
        when the box's program does not say how its text is scrolled, when none of it is out of sight, or more than
        a few views of it: the box is left alone then, and the typing is of what it shows."""
        near = round(24 * self.scale)  # (what scrolls a box is a little bigger than the box: a bar stands beside it)
        found = self.session.box_scroll((int(seen[0]) - near, int(seen[1]) - near, int(seen[2]) + near, int(seen[3]) + near))
        height = seen[3] - seen[1]
        if not found or not 0 < found[1] < 100 or found[0] <= 0 or height < 8:
            return None, None
        at, share = found
        reach = height * (100 / share - 1)  # rows there are to go through from its top to its end,
        hidden = at / 100 * reach           # ... and how many of them are above what it shows now
        step = height - max(near, height / 4)
        if hidden < 4 * self.scale or step < 8 or math.ceil(hidden / step) > 1 + self.MOST_VIEWS:
            return None, None
        self.change.shown_early.wait(0.3)  # (the layer has its own first look at the screen before the box is sent anywhere)
        last = self.change._beneath()  # (looked at once the new text is drawn)
        back = (at, last, where)
        try:
            pages, shown = [], last
            for k in range(math.ceil(hidden / step)):
                if not self.session.box_scroll_to(100 * k * step / reach):
                    raise OSError("the box did not take it")
                shown = self._moved(shown, where)
                pages.append((k * step, shown))
            return pages + [(hidden, last)], back
        except Exception as e:
            log.info("Convert: the text above what the box shows could not be looked at (%s: %s); the typing is of what it shows", type(e).__name__, e)
            self._back(*back)
            return None, None

    def _back(self, at, last, where, patience=0.6):
        """The box is sent back to where its text was, and is given a moment to show it."""
        try:
            self.session.box_scroll_to(at)
            end = time.perf_counter() + patience
            while not self._alike(self.change.under(), last, where):
                if time.perf_counter() > end:
                    log.info("Convert: the box does not show its text as it did before it was looked through")
                    break
                time.sleep(0.02)
        except Exception:
            log.exception("Convert: the box could not be sent back to the end of its text")

    def over(self):
        """The conversion has ended, however it ended: nothing stays lying over the box."""
        self._lights_out()
        if self.veil:
            self.veil.end("over")  # (it goes by itself when the typing is at its end; said here for every other ending)
        if self.cover:
            self.cover.go(0.08)
        if self.change and self.change.go_at is None:
            self.change.close()  # nothing went in: the box looks as it does in the picture, which is simply taken off
