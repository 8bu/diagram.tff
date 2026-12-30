"""Design-unit geometry (UPM 1000) of the sequence diagram font, shared with its tests.

Participants are columns, `PITCH` apart, in declaration order. Every statement is
one row of height `ROW`, growing downward below the participant boxes, which are
repeated under the last row. Nothing is measured or searched: a column and a row
fix every position.
"""
from .core import CHAR
from .seq_schema import MAX_PARTICIPANTS, MAX_ROWS

PITCH = 1400              # between lifelines
HEAD = 360                # height of the boxes above the first row and below the last
ROW = 300

BOX_HALF = 560            # half width of a participant box
BOX = -80, -320           # its top and bottom in the upper block
BOTTOM_SHIFT = 40         # the lower block's box is this much higher
ACTOR_SHIFT = -20         # and its stick figure this much lower
NAME_Y = -236             # baseline of a name in a box
ACTOR_NAME_Y = -300       # and under a stick figure

LINE_Y = -200             # a message's arrow, below its row's top
LABEL_Y = -150            # baseline of its label
LOOP_OUT = 220            # a message to itself: how far right, how far down
LOOP_DOWN = 70
LOOP_TEXT = 40            # its label starts this far right of the lifeline
HEAD_LONG, HEAD_HALF = 60, 28   # arrowhead
CROSS = 28                # half size of the cross of `-x`
CROSS_AT = 40             # its centre, before the line's end
NUMBER_RADIUS = 52
NUMBER_SIZE = 0.7
DASH, PERIOD = 30, 60     # dashed lines

NOTE = -30, -270          # top and bottom of a note
NOTE_EDGE = 600           # a note over lifelines reaches this far beyond them
NOTE_NEAR, NOTE_FAR = 100, 1300   # a note beside a lifeline, from and to
NOTE_Y = -186
TILE = 1050               # widest piece of a note: see the Chromium trap in the README

FRAME_PAD = 700           # a frame reaches this far beyond its outer lifelines
FRAME_WIDE = PITCH - 20   # where something stands beside an outer lifeline
FRAME_INSET = 60          # the inner of two frames, on each side
FRAME_TOP = -60           # top border in the opening row, and the dashed line of `else`
FRAME_END = -150          # bottom border in the closing row
TAB_WIDTH, TAB_HEIGHT, TAB_CUT = 330, 120, 40
TAB_Y = -144              # baseline of `loop`, `alt`...
TITLE_Y = -260            # baseline of a frame's condition
DIVIDER_Y = -220          # and of an `else` condition

ASCENT = 100
DEPTH = 2 * HEAD + MAX_ROWS * ROW + 100


def column_x(column):
    """A lifeline."""
    return (column + 1) * PITCH


def middle_x(half):
    """`half` half-pitches right of the first lifeline."""
    return column_x(0) + half * PITCH // 2


def row_y(row):
    """The top of a row."""
    return -HEAD - row * ROW


def advance(participants):
    return column_x(participants)


def note_span(side, a, b):
    """(left, right) of a note."""
    if side == "over":
        return column_x(a) - NOTE_EDGE, column_x(b) + NOTE_EDGE
    if side == "left":
        return column_x(a) - NOTE_FAR, column_x(a) - NOTE_NEAR
    return column_x(a) + NOTE_NEAR, column_x(a) + NOTE_FAR


def note_half(side, a, b):
    """The middle of a note's text, as `middle_x` takes it."""
    return a + b if side == "over" else 2 * a - 1 if side == "left" else 2 * a + 1


def note_tiles(x0, x1):
    """[(x, width, is first, is last)] of the pieces of a note."""
    count = -(-(x1 - x0) // TILE)
    edges = [x0 + (x1 - x0) * n // count for n in range(count + 1)]
    return [(x, end - x, n == 0, n == count - 1) for n, (x, end) in enumerate(zip(edges, edges[1:]))]


def frame_edges(depth, wide_lo, lo, hi, wide_hi):
    """(left, right) of a frame."""
    inset = FRAME_INSET * (depth - 1)
    return (column_x(lo) - (FRAME_WIDE if wide_lo else FRAME_PAD) + inset,
            column_x(hi) + (FRAME_WIDE if wide_hi else FRAME_PAD) - inset)


assert column_x(MAX_PARTICIPANTS) + FRAME_WIDE < 32767 and DEPTH < 32767  # font positions are 16-bit
assert 2 * NOTE_EDGE >= CHAR * 18
