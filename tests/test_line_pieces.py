"""A line of an input box that its program gives in pieces is one line.

Seen while a conversion was filmed in a browser's box whose style keeps the space a line is broken at (white-space:
pre-wrap, which a great many chat boxes on web pages have): the browser gives that space as a rectangle of its own,
five pixels wide, at the end of its line. Three lines of English came as five rectangles and four lines as seven, and
each rectangle was taken for a line. A conversion typed in line by line then believed the box had grown by two lines
at a stroke, laid what it shows over the wrong lines, and showed the answer's later lines only when it was all over.

What is checked: what the program takes from a box as "a rectangle for each line" is that, however many pieces the
box's own program gives a line in. The numbers are the ones the browser gave."""
from _app import APP

import ctypes

import inputbox

# ---- the box's program, stood in for: a text range that gives these numbers (left, top, width, height, one after the other)
real_method, real_doubles = inputbox._method, inputbox._doubles
given = []


def fake_method(obj, index, *argtypes):
    def call(*args):
        if index == inputbox._RANGE_RECTANGLES:
            args[0]._obj.value = 1      # (an array is handed back: what is in it is `given`)
        return 0
    return call


inputbox._method, inputbox._doubles = fake_method, lambda array: list(given)
try:
    def lines_of(numbers):
        given[:] = numbers
        return inputbox._range_rectangles(ctypes.c_void_p(1))

    # 1 ---- four lines of English in a browser's box that keeps the spaces its lines are broken at
    seven = [274, 547, 531, 21, 804, 547, 5, 21,
             274, 571, 527, 21, 801, 571, 5, 21,
             274, 595, 523, 21, 797, 595, 5, 21,
             274, 619, 68, 21]
    assert lines_of(seven) == [(274, 547, 809, 568), (274, 571, 806, 592), (274, 595, 802, 616), (274, 619, 342, 640)], lines_of(seven)
    # (three lines of it: five rectangles)
    assert [line[1] for line in lines_of(seven[:16] + [274, 595, 83, 21])] == [547, 571, 595]
    # (and what it gave where no line was broken at a space, Chinese text: a rectangle a line, left as they are)
    two = [274, 595, 544, 21, 274, 619, 384, 21]
    assert lines_of(two) == [(274, 595, 818, 616), (274, 619, 658, 640)]
    print("1 OK the space a line is broken at, given as a piece of its own, belongs to its line: as many lines as the box shows")

    # 2 ---- pieces of one line need not be exactly as high: two kinds of letters on a line, each given by itself
    assert lines_of([10, 100, 190, 20, 200, 102, 100, 17, 10, 121, 150, 20]) == [(10, 100, 300, 120), (10, 121, 160, 141)]
    # ... but lines stay lines: also where one reaches a little into the next (lines set close), and in fractions of a pixel
    assert len(lines_of([10, 100, 290, 21, 10, 119, 290, 21, 10, 138, 120, 21])) == 3
    assert lines_of([10.5, 100.25, 200.0, 20.5, 10.5, 121.25, 90.0, 20.5]) == [(10.5, 100.25, 210.5, 120.75), (10.5, 121.25, 100.5, 141.75)]
    # an empty line between two others, given as a rectangle with no width, is a line of its own
    assert len(lines_of([10, 100, 290, 21, 10, 121, 0, 21, 10, 142, 120, 21])) == 3
    # ... while a piece with no width at the end of a line that holds text is part of that line
    assert lines_of([10, 100, 290, 21, 300, 100, 0, 21]) == [(10, 100, 300, 121)]
    assert lines_of([]) == [] and lines_of([10, 100, 290, 21]) == [(10, 100, 300, 121)]
    print("2 OK pieces not quite as high are still one line; lines set close, empty lines and a single line stay what they are")
finally:
    inputbox._method, inputbox._doubles = real_method, real_doubles
print("ALL OK")
