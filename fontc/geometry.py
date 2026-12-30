"""Design-unit geometry (UPM 1000) shared by the font builders and the tests.

`dsl.js` repeats what it needs to order a top-down ERD; `test_dsl.py` holds the
two together.

Tables grow downward from their header in row units. Left to right, they sit in
columns by rank; lines only use the gutters between columns and the highway
lanes above all tables. Top to bottom, they sit in rows by rank; lines only use
the gutters between columns and the lane band above each rank. So a line can
never enter a table.
"""
from .core import CHAR
from .schema import MAX_FIELDS, MAX_FIELD_NAME, MAX_LABEL, MAX_REFS, MAX_TABLES, MAX_TYPE

SCALE = 0.5               # font units per design unit of the ERD fonts
ROW = 170
DIVIDE = 30               # a column divider stands this far left of the next column
LINE = 14                 # stroke width of borders and lines
# Tables come in two widths, narrow and wide. A diagram is wide when a name or
# a type is longer than the narrow columns, or a table has many keys. Columns
# are, left to right: type, name, key badge.
WIDTHS = 1600, 2200
TYPE_X = 40
NAME_X = 640, 940         # by width
KEY_X = 1420, 2060
NARROW_NAME, NARROW_TYPE, NARROW_TITLE = 11, 9, 25   # longest texts of a narrow diagram
NARROW_COMMENT = 22
NARROW_KEYS, NARROW_INCOMING = 4, 8                  # most keys out of and into a table
LANE = 24                 # pitch between routing channels / highway lanes
# Every relationship ends in a strip left of its target table that no other line
# enters: its label, then its marker.
LABEL_CHAR = 48                          # advance of a label character
# A comment is a small second line under its field's name, which moves up.
COMMENT_CHAR, COMMENT_BASELINE, RAISE = 34, -152, 34
ZONE = 240 + MAX_LABEL * LABEL_CHAR      # width of that strip
# Markers, as large as Mermaid's: half a bar's length and a circle's radius. The
# small size is for edges with so many keys that the large ones would touch, the
# smallest for loops, whose two ends share one row.
BAR, RADIUS = (60, 35, 30), (40, 25, 22)
CROWDED = 12              # keys on one table edge from which markers are small
DASH, PERIOD = 30, 60     # dashed lines
# Advance of a field name and of a type, by how many characters it has at most.
# Long ones are condensed, so that they still fit their column.
NAME_WIDTHS = {18: CHAR, 24: 44, MAX_FIELD_NAME: 32}
TYPE_WIDTHS = {14: CHAR, 18: 46, MAX_TYPE: 34}
CHANNEL_X = 230           # first channel right of a table, clear of its marker
GUTTER = CHANNEL_X + (MAX_REFS - 1) * LANE + 40 + ZONE
MARGIN = 280              # room for a loop beside the first column
# A relationship of a table with itself: a loop this far out from its row, with
# its ends this far above and below the row's middle.
LOOP, LOOP_PORT = 240, 44
LOOP_DOWN = 102           # its middle below the row's top: clear of a large marker above; even
PORT = 35                 # outgoing lines sit above the row centre, incoming below

RANKS = MAX_TABLES
MAX_TOP = (MAX_TABLES - 1) * (MAX_FIELDS + 2)
UNITS = range(0, MAX_TOP + MAX_FIELDS + 1)   # absolute row of a field or header, in row units
ASCENT = 100 + MAX_REFS * LANE + 40


def column_x(rank, wide):
    return MARGIN + rank * (WIDTHS[wide] + GUTTER)


def channel(k):
    return CHANNEL_X + k * LANE


def highway(k):
    return 100 + k * LANE


def port_out(unit):
    return -unit * ROW - ROW // 2 + PORT


def port_in(unit):
    return -unit * ROW - ROW // 2 - PORT


def advance(max_rank, wide):
    return column_x(max_rank, wide) + WIDTHS[wide] + MARGIN


# ---- top to bottom ----------------------------------------------------------
UNIT = 100                # grid of the ports, horizontally
GAP = 400                 # between the tables of a rank
# Half a table pitch and half a table, in units, by width: tables of a rank are
# two half pitches apart.
SLOT = tuple((w + GAP) // 2 // UNIT for w in WIDTHS)
CENTRE = tuple(w // 2 // UNIT for w in WIDTHS)
TB_LANE = 40              # pitch of the horizontal lanes between two ranks
CHANNEL = 24              # pitch of the vertical channels left of all tables
# Left of the tables: room for half a label, and for the side channels of lines
# that skip a rank.
TB_MARGINS = 200, 1100
NUDGE = 30                # keeps a bent line's upper end off the grid of the ports
MARKER = 200              # first lane below the top of a gap: room for the source marker
LOW = 440                 # the part of the last vertical that carries marker and label
BOTTOM = 440              # lowest lane above the bottom of a gap: below it, marker and labels
LABEL_ROWS = 280, 380     # centre of a label above the target table

# Units a table edge spreads its ports over, either side of its middle: at the
# referenced end and at the referencing end, by width.
SPREAD = (7, 10), (6, 10)
# Units between ports, by their number. The last label of a table and the first
# of the next one share a row when the table has an odd number of ports, so those
# keep their end ports in: five of them stand four units apart, not five.
GAP_PITCH = {2: 10, 3: 8, 4: 6, 5: 4, 6: 4, 7: 3}


def is_wide(tables, top_down=True):
    """1 for a diagram of wide tables, else 0: what the font finds by itself.

    Only top to bottom do keys share the table's edges, so only there can their
    number widen the tables.
    """
    fields = [f for table in tables for f in table.fields]
    referencing = [sum(f.ref is not None and f.ref[0] != i for f in table.fields) for i, table in enumerate(tables)]
    referenced = [sum(f.ref is not None and f.ref[0] == i != c for c, t in enumerate(tables) for f in t.fields)
                  for i in range(len(tables))]
    return int(any(len(f.name) > NARROW_NAME or len(f.type) > NARROW_TYPE for f in fields)
               or any(len(t.name) > NARROW_TITLE for t in tables)
               or any(len(f.comment) > NARROW_COMMENT for f in fields)
               or top_down and (max(referencing) > NARROW_KEYS or max(referenced) > NARROW_INCOMING))


def port_x(slot, i, n, end, wide):
    """x of port i of n of a table, from the left margin."""
    return (slot * SLOT[wide] + CENTRE[wide] + port(i, n, end, wide)) * UNIT


def side_channel(k):
    """x of the channel of key k, from the left edge of the diagram."""
    return 60 + k * CHANNEL


def pitch(n, end, wide):
    """Units between neighbouring ports of n; `end` is 0 referenced, 1 referencing."""
    if n < 2:
        return 0
    most = 2 * SPREAD[end][wide] // (n - 1)
    return min(GAP_PITCH.get(n, most), most)


def port(i, n, end, wide):
    """Position of port i of n, in units from the middle of the table edge."""
    step = pitch(n, end, wide)
    return -(step * (n - 1) // 2) + i * step


def label_row(i, n, wide):
    """Neighbouring labels alternate between two rows where ports are close."""
    return i % 2 if 0 < pitch(n, 1, wide) * UNIT < MAX_LABEL * LABEL_CHAR else 0


def label_y(row):
    return LABEL_ROWS[row]


def band(lanes):
    """Rows of the gap above a rank with this many lines in it."""
    return -(-(MARKER + BOTTOM + lanes * TB_LANE) // ROW)


def from_top(lane):
    """A lane for a line into the rank below: distance below the top of the gap."""
    return MARKER + lane * TB_LANE


def from_bottom(lane):
    """A lane where a line leaves for the channel: distance above the bottom of the gap."""
    return BOTTOM + lane * TB_LANE


def rise(rows, lane):
    """From the top of the low vertical up to a lane, in a gap of `rows`."""
    return rows * ROW - from_top(lane) - LOW


def drop(rows, lane):
    """From a source port `rows` above its gap down to a lane."""
    return rows * ROW + from_top(lane)


def leave(rows, lane):
    """From a source port down to a channel lane; `rows` reaches the bottom of its gap."""
    return rows * ROW - from_bottom(lane)


def down_advance(last, wide):
    """Width, right of the margin, of a diagram whose widest rank has `last` + 1
    tables. A label on an outermost port reaches past its table.
    """
    return 2 * last * SLOT[wide] * UNIT + WIDTHS[wide] + MAX_LABEL * LABEL_CHAR // 2


# Top row of the last rank when every rank is as tall as it can be.
MAX_Y = ((MAX_TABLES - 1) * (MAX_FIELDS + 2) + (MAX_TABLES - 1) * band(1)
         + 2 * MAX_REFS * TB_LANE // ROW + 2)
TB_ASCENT = 100
