"""Design-unit geometry (UPM 1000) of the flowchart fonts, shared with their tests.

Every length is in the frame of a top-down chart: `u` runs the way the edges
point, `v` across them. `xy` turns a point of that frame into one of a font, so
one layout draws all four directions.

Nodes sit in ranks along u, centred across v in pitches of `h` half a pitch.
An edge leaves the far side of its source, turns into a lane of its own in the
gap before the target rank and enters a port on the near side of the target. An
edge that does not go to the next rank (it skips one, runs back or loops) turns
in the gap after its source, runs along a channel left of (LR: above) all nodes,
and turns again before its target. An edge with a marker at its source leaves
beside the middle of the node, at `stem`.
"""
import math

from .core import LINE_HEIGHT
from .flow_schema import MAX_LINE, MAX_NODES, MAX_STATE_LINE

DIRECTIONS = ("TD", "BT", "LR", "RL")
RANKS = MAX_NODES
HALF = 160                # half height of most nodes
TALL = 240                # half height of diamonds and circles
TALL_SHAPES = ("diamond", "circle", "double")
RADIUS = 40               # corner radius of rounded nodes
CAP = 40                  # half height of the ellipse on top of a cylinder
SLANT = 60                # of the sides of hexagons, flags, parallelograms and trapezoids
RING = 40                 # between the two outlines of a double circle
BAR = 50                  # from the side of a subroutine to its inner line
BORDER = 12               # node outline
TILE_SEAM = 4             # overlap of the two shape tiles, to hide their joint
# The pseudostates of a state diagram: (half width, half height). The dot of
# `start`, the rings of `end` and the diamond of `choice` take every line at their
# middle; `fork`, a bar across the way of the edges (`vfork` when they run across
# the page), is as wide as its ports.
PSEUDO = {"start": (80, 80), "end": (90, 90), "choice": (100, 100), "fork": (360, 24), "vfork": (24, 160)}
POINTS = ("start", "end", "choice")

# Node width by the length of its longest line: (length, box, diamond).
BUCKETS = ((8, 720, 720), (13, 900, 1080), (18, 1200, 1440), (22, 1440, 1728))
STATE_BUCKETS = 3         # the first ones, all that a state diagram's shorter labels need
assert (BUCKETS[-1][0], BUCKETS[STATE_BUCKETS - 1][0]) == (MAX_LINE, MAX_STATE_LINE)
# The widest node of a chart picks its class, which sets the pitch of its nodes.
WIDEST = (720, 1080, 1440, 1728)
ACROSS_GAP = 200          # between nodes of a rank, top to bottom
ROW = 600                 # pitch of the nodes of a rank, left to right

LANE = 60                 # pitch of routing lanes and side channels
HEAD = 60                 # from a node's column to the first lane leaving it
MARGIN = 40
ARROW = 60                # length of a marker
ARROW_HALF = 22
THICK = 24                # width of a thick line
DASH, PERIOD = 30, 56     # of a dotted line

SMALL = 0.7               # edge label size
SMALL_CHAR = 42
LABEL_PAD = 10            # of its background, at each end
TEXT_DOWN = 36            # baseline of a node label below the node centre
LINES_DOWN = (-28, 100)   # baselines of a label of two lines
LABEL_DOWN = 26           # baseline of an edge label below its centre


def _grid(step, count):
    return tuple(range(-step * (count - 1) // 2, step * (count - 1) // 2 + 1, step))


# Offsets of the incoming ports from the middle of a node's side, by their
# number. None is 0: an edge that does not run straight keeps off the line that
# leaves a node of the same column. Past four, the ports share one grid.
TD_PORTS = {1: (70,), 2: (-105, 105), 3: (-260, 70, 260), 4: (-285, -95, 95, 285),
            8: _grid(100, 8), **{m: _grid(100, 8)[(8 - m) // 2:][:m] for m in (5, 6, 7)}}
LR_PORTS = {1: (45,), 2: (-60, 60), 3: (-135, 45, 135), 4: (-135, -45, 45, 135),
            8: _grid(40, 8), **{m: _grid(40, 8)[(8 - m) // 2:][:m] for m in (5, 6, 7)}}


class Frame:
    """The lengths of one direction in one width class."""

    def __init__(self, direction, wide=0):
        self.direction, self.wide = direction, wide
        self.down = direction in ("TD", "BT")
        self.ports = TD_PORTS if self.down else LR_PORTS
        self.stem = -25 if self.down else -80  # apart from every port
        # Length of a rank along u, and half the pitch of its nodes across.
        self.column = 2 * TALL if self.down else WIDEST[wide]
        self.half_pitch = (WIDEST[wide] + ACROSS_GAP) // 2 if self.down else ROW // 2
        # From the last lane to the target column: room for the labels.
        self.tail = 4 * LANE if self.down else 8 * LANE
        self.base = HEAD + self.tail  # a gap without lanes
        # A line that turns towards a port first goes to this far short of the column.
        self.short = max(abs(o) for side in self.ports.values() for o in side) + 40
        self.ascent = self.line_ascent()

    def xy(self, u, v):
        d = self.direction
        return (v, -u) if d == "TD" else (v, u) if d == "BT" else (u, -v) if d == "LR" else (-u, -v)

    def uv(self, x, y):
        d = self.direction
        return (-y, x) if d == "TD" else (y, x) if d == "BT" else (x, -y) if d == "LR" else (-x, -y)

    def centre(self, rank, cum):
        """u of the middle of a rank, with `cum` lanes before it."""
        return MARGIN + self.column // 2 + rank * (self.column + self.base) + cum * LANE

    def across(self, slot):
        """v of the middle of a node: slots are half a pitch apart."""
        return (slot + 1) * self.half_pitch

    def length(self, rank, cum):
        """The extent along u of a chart whose last rank is `rank`, `cum` lanes in all."""
        return self.centre(rank, cum) + self.column // 2 + MARGIN

    def lanes_before(self, into):
        """The lanes before the first rank: none, or its own after room for labels."""
        return into + self.tail // LANE if into else 0

    def channel(self, k):
        return -(k + 1) * LANE

    def line_ascent(self):
        """The ascent of a line of the font (`ASCENT` in dsl.js). A chart that runs
        up hangs from line breaks before its string; a chart that runs across
        keeps its side channels above its baseline."""
        return 100 if self.direction == "TD" else LINE_HEIGHT

    def box(self, shape, bucket):
        """(half extent along u, half extent across) of a node."""
        width, height = size(shape, bucket)
        return (height, width) if self.down else (width, height)

    def reach(self, shape, bucket, offset, far=False):
        """How far the outline lies from the node's centre along u, `offset`
        across: towards the source of the edges, or `far` from it."""
        points = [self.uv(x, y) for x, y in outline(shape, bucket)]
        found = []
        for (u0, v0), (u1, v1) in zip(points, points[1:] + points[:1]):
            if min(v0, v1) <= offset <= max(v0, v1):
                found += [u0, u1] if v0 == v1 else [u0 + (u1 - u0) * (offset - v0) / (v1 - v0)]
        return round(max(found) if far else -min(found))


def size(shape, bucket_):
    """(half width, half height) of a node."""
    if shape in PSEUDO:
        return PSEUDO[shape]
    width = BUCKETS[bucket_][2 if shape == "diamond" else 1]
    return width // 2, TALL if shape in TALL_SHAPES else HALF


def _arc(cx, cy, rx, ry, a, b, steps=8):
    """Points of an ellipse from the angle a to b, in degrees."""
    at = (math.radians(a + (b - a) * n / steps) for n in range(steps + 1))
    return [(round(cx + rx * math.cos(t)), round(cy + ry * math.sin(t))) for t in at]


def sides(shape, bucket_):
    """The left and right side of a node's outline around its centre, each from
    the top middle to the bottom middle, both ends left out."""
    w, h = size(shape, bucket_)
    if shape in ("diamond", "choice"):
        left, right = [(-w, 0)], [(w, 0)]
    elif shape in ("circle", "double", "start", "end"):
        left = _arc(0, 0, w, h, 90, 270, 16)[1:-1]
        right = [(-x, y) for x, y in left]
    elif shape in ("round", "stadium"):
        r = RADIUS if shape == "round" else h
        left = _arc(-w + r, h - r, r, r, 90, 180, 6) + _arc(-w + r, -h + r, r, r, 180, 270, 6)
        right = [(-x, y) for x, y in left]
    elif shape == "cylinder":
        left = _arc(0, h - CAP, w, CAP, 90, 180)[1:] + _arc(0, -h + CAP, w, CAP, 180, 270)[:-1]
        right = [(-x, y) for x, y in left]
    else:
        # x of the top and bottom corner, as far inwards from the side.
        top_left, bottom_left, top_right, bottom_right = {
            "lean_right": (SLANT, 0, 0, SLANT), "lean_left": (0, SLANT, SLANT, 0),
            "trapezoid": (SLANT, 0, SLANT, 0), "inv_trapezoid": (0, SLANT, 0, SLANT),
            "hexagon": (SLANT, SLANT, SLANT, SLANT),
        }.get(shape, (0, 0, 0, 0))
        left = [(-w + top_left, h), (-w + bottom_left, -h)]
        right = [(w - top_right, h), (w - bottom_right, -h)]
        if shape == "hexagon":
            left.insert(1, (-w, 0))
            right.insert(1, (w, 0))
        elif shape == "asymmetric":
            left.insert(1, (-w + SLANT, 0))
    # Two arcs may share an end.
    return list(dict.fromkeys(left)), list(dict.fromkeys(right))


def outline(shape, bucket_):
    """A node's outline, counterclockwise from the top middle."""
    _, h = size(shape, bucket_)
    left, right = sides(shape, bucket_)
    return [(0, h), *left, (0, -h), *right[::-1]]


def bucket(label):
    longest = max(map(len, label.split("\n")))
    return next(n for n, (limit, _, _) in enumerate(BUCKETS) if longest <= limit)


def wide_class(shape, bucket_):
    width = 2 * size(shape, bucket_)[0]
    return next(n for n, widest in enumerate(WIDEST) if width <= widest)
