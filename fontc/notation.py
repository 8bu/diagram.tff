"""What the table layouts draw: the notation of entity relationship diagrams and
of class diagrams, their markers and the shape of their boxes.

`build.glyphs_and_rules` takes one. Markers are drawn in (d, w): distance from
the box's edge, offset across the line; `at` turns that into glyph coordinates.
"""
import math
from dataclasses import dataclass

from . import geometry as G
from .core import BLACK, CHAR, PALETTE, THEME_FILL, THEME_STROKE, WHITE
from .schema import CARDS, MAX_FIELD_NAME, PARENTS, TEXT_CHARS


@dataclass(frozen=True)
class Notation:
    # The forms of the upper and of the lower end of a relationship, {form: mark}.
    # The first of each has no mark: it is the default.
    parents: dict
    cards: dict
    parent_marks: object   # (form, at, size) -> COLR layers
    child_marks: object    # (card, size, at) -> COLR layers
    columns: bool          # rows hold a type, a name, key badges and a comment
    name_x: tuple          # of the text of a row, by table width
    narrow_name: int       # longest text of a row in a narrow diagram
    narrow_title: int
    name_widths: dict      # {longest text: advance of its characters}
    type_widths: dict
    text_chars: str
    multiplicity: bool     # texts beside the two ends of a relationship
    palette: list


def clockwise(points):
    """TrueType's outer direction, so that overlapping strokes of a marker add up."""
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    return points if area < 0 else points[::-1]


# ---- entity relationship ----------------------------------------------------


def bar(d, size, at):
    half, across = G.LINE // 2, G.BAR[size]
    return clockwise([at(d - half, -across), at(d - half, across), at(d + half, across), at(d + half, -across)])


def foot(size, at):
    """The crow's foot: two prongs that spread from the line to the table."""
    half, across = G.LINE // 2 + 1, G.BAR[size]
    return [clockwise([at(130, -half), at(130, half), at(0, side * across + half), at(0, side * across - half)])
            for side in (-1, 1)]


def ring(d, size, at):
    """The circle of an "optional" marker: a white disk, then its outline."""
    x, y = at(d, 0)
    radius = G.RADIUS[size]

    def circle(r, turn):
        return [(round(x + r * math.cos(turn * i * math.pi / 12)), round(y + r * math.sin(turn * i * math.pi / 12)))
                for i in range(24)]
    return [([circle(radius - 4, -1)], WHITE), ([circle(radius, -1), circle(radius - G.LINE, 1)], BLACK)]


def erd_parent_marks(form, at, size=0):
    """The marker at the referenced table: a key of PARENTS."""
    if form == "o|":
        return [([bar(60, size, at)], BLACK), *ring(135, size, at)]
    return erd_child_marks(form, size, at)


def erd_child_marks(card, size, at):
    """The marker at the referencing table."""
    if card == "o{":
        return [(foot(size, at), BLACK), *ring(175, size, at)]
    if card == "|{":
        return [([*foot(size, at), bar(155, size, at)], BLACK)]
    if card == "||":
        return [([bar(60, size, at), bar(110, size, at)], BLACK)]
    return [([bar(60, size, at)], BLACK), *ring(130, size, at)]  # o|


ERD = Notation(PARENTS, CARDS, erd_parent_marks, erd_child_marks, True, G.NAME_X, G.NARROW_NAME, G.NARROW_TITLE,
               G.NAME_WIDTHS, G.TYPE_WIDTHS, TEXT_CHARS, False, PALETTE)


# ---- class diagrams ---------------------------------------------------------

# The mark of each end of a relation, as the string writes it: at the upper
# class, and at the lower (`dsl.js`).
CLASS_PARENTS = {"none": "", "triangle": "?", "composition": "@", "aggregation": "#", "arrow": "%"}
CLASS_CARDS = {"none": "", "triangle": "!", "composition": "&", "aggregation": "+", "arrow": "^"}
# The multiplicity at the upper and at the lower end follows these, and a row
# that begins with CENTRE is centred. All stand in the string only.
PARENT_MULTIPLICITY, CHILD_MULTIPLICITY, CENTRE = "\u2220", "\u2221", "\u2222"
MAX_MULTIPLICITY = 4
CLASS_CHARS = TEXT_CHARS + "\u00ab\u00bb"  # the marks of an annotation
TIP = 16                 # half width of a marker's strokes
# The length of a marker and its half width, by size.
LENGTH, HALF = (150, 110, 90), (60, 40, 30)


def stroke(a, b, width=G.LINE):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    ox, oy = -dy / n * width / 2, dx / n * width / 2
    return clockwise([(round(x), round(y)) for x, y in
                      ((a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy), (b[0] - ox, b[1] - oy), (a[0] - ox, a[1] - oy))])


def class_marks(form, at, size=0):
    """A UML marker, its point on the box's edge."""
    length, half = LENGTH[size], HALF[size]
    if form == "none":  # a stub of the line itself
        return [([clockwise([at(0, -G.LINE // 2), at(0, G.LINE // 2), at(G.LINE, G.LINE // 2),
                             at(G.LINE, -G.LINE // 2)])], BLACK)]
    if form == "arrow":
        return [([stroke(at(0, 0), at(length * 2 // 3, side * half)) for side in (-1, 1)], BLACK)]
    if form == "triangle":
        points = [at(0, 0), at(length * 4 // 5, half), at(length * 4 // 5, -half)]
    else:
        points = [at(0, 0), at(length // 2, half * 2 // 3), at(length, 0), at(length // 2, -half * 2 // 3)]
    outline = [stroke(a, b) for a, b in zip(points, points[1:] + points[:1])]
    fill = BLACK if form == "composition" else WHITE
    return [([clockwise(points)], fill), (outline, BLACK)]


def _class_palette():
    """Mermaid's one colour for classes, in place of the ERD theme's twelve."""
    palette = list(PALETTE)
    palette[THEME_FILL:THEME_STROKE] = ["#ECECFF"] * (THEME_STROKE - THEME_FILL)
    palette[THEME_STROKE:] = ["#9370DB"] * (len(PALETTE) - THEME_STROKE)
    return palette


CLASS = Notation(CLASS_PARENTS, CLASS_CARDS, class_marks, lambda form, size, at: class_marks(form, at, size), False,
                 (60, 60), 25, G.NARROW_TITLE, {MAX_FIELD_NAME: CHAR}, {MAX_FIELD_NAME: CHAR}, CLASS_CHARS, True,
                 _class_palette())
