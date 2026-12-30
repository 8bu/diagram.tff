"""Compile the flowchart and state diagram fonts: GSUB computes the layout, GPOS places it.

    uv run -m fontc.build   # also writes build/{flowchart,stateDiagram}{,-bt,-lr,-rl}.ttf, .woff2 and demo pages

A state diagram is a chart with other shapes: its states are rounded nodes, and
its pseudostates are drawn as `flow_geometry.PSEUDO` has them.

One layout draws all four directions (see `flow_geometry`). All glyphs but the
margin at the start and the end of the chart are zero-advance marks. The shaped
run starts with a spine of registers, which finds the number of nodes of each
rank and of lanes above it, then holds for each node and each of its edges:

    R O place... values... box ts label...
    codes values... place [trunk, marker] line... place [line, marker] [label...]

A node or an edge copies the registers it needs and turns them into glyphs. An
edge takes the values of its two ends from the node it names and from the node
it is written in: from the source to it, or, running back, from it to the
target. A position is a sum of two glyphs, one of the rank and one of the lanes
before it, which keeps the values per node few. A chart is narrow, medium or
wide, by its widest node; every glyph that depends on that has a twin for each
width, and a last lookup swaps them in. A line's pieces likewise have a dotted
and a thick twin.
"""
import math
import re
from concurrent.futures import ProcessPoolExecutor

from fontTools.pens.ttGlyphPen import TTGlyphPen

from . import flow_geometry as G
from .core import (BEND, BLACK, CHAR, LINE, OUT, PALETTE, ROOT, STRONG, TINT, WHITE, Features, Font,
                  Registers, bend, compile_font, dashed, hline, one, rect, text_outlines, vline)
from .flow_schema import (FLOW_MARKS, ESCAPES, LETTERS, MAX_EDGE_LABEL, MAX_EDGES, MAX_NODES, MARKERS, PORT_CODES,
                         PORTS, SHAPES, STYLES, TEXT_CHARS, state_shapes)
from .jsdsl import text_of
from .schema import CLASSES, PAD_CHAR

KINDS = ("flowchart", "stateDiagram")
FAMILIES = {(kind, d): kind if d == "TD" else f"{kind} {d}" for kind in KINDS for d in G.DIRECTIONS}
# The file of each family: build/flowchart-lr.ttf is "flowchart LR".
FONTS, STATE_FONTS = ({d: OUT / f"{kind}{'' if d == 'TD' else '-' + d.lower()}.ttf" for d in G.DIRECTIONS}
                      for kind in KINDS)
SOLID = ("start", "fork", "vfork")  # shapes filled with ink
SCALE = 0.5               # of the design units: a chart is tens of em long
INK = "#28253D"           # text and node outlines, Mermaid's
# Mermaid's ink, the background of its edge labels and the fill and border of its
# nodes, after the shared colours.
COLORS = [*PALETTE, INK, "#E8E8E8", "#ECECFF", "#9370DB"]
NODE_LINE, LABEL_FILL, NODE_FILL, NODE_BORDER = range(len(PALETTE), len(COLORS))

E = range(MAX_NODES)
RANKS = range(G.RANKS)
COUNT = range(MAX_NODES + 1)                     # nodes of a rank
SLOTS = range(2 * MAX_NODES - 1)                 # node position, in half pitches
K = range(MAX_EDGES)                             # lanes, and side channels
LANES = range(MAX_EDGES + 1)                     # how many
CUM = range(2 * MAX_EDGES + 8 + 1)               # lanes before a rank: at most `tail` of LR over the edges'
SPANS = range(1 - MAX_NODES, MAX_NODES)          # ranks an edge goes down
LONG = [j for j in SPANS if j != 1]              # through a side channel
DS = range(1 - SLOTS[-1] - 1, SLOTS[-1] + 1)
SPINE = ("in", "lv", "bd", "cu", "cn", "mx", "wd", "off")
MARKS = [m for m in MARKERS]                     # None, "arrow", "circle", "cross"
STYLE_SUFFIX = {"solid": "", "dotted": "d", "thick": "t"}


def inset(points, d):
    """A counterclockwise outline, moved `d` inwards."""
    def shifted(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        return (a[0] - dy / n * d, a[1] + dx / n * d), (dx, dy)

    out = []
    for i, p in enumerate(points):
        (a, r), (b, s) = shifted(points[i - 1], p), shifted(p, points[(i + 1) % len(points)])
        cross = r[0] * s[1] - r[1] * s[0]
        if abs(cross) < 1e-9 * math.hypot(*r) * math.hypot(*s):
            out.append((round(b[0]), round(b[1])))
            continue
        t = ((b[0] - a[0]) * s[1] - (b[1] - a[1]) * s[0]) / cross
        out.append((round(a[0] + r[0] * t), round(a[1] + r[1] * t)))
    return out


def stroke(a, b, width):
    """The quad of a straight stroke."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    ox, oy = -dy / n * width / 2, dx / n * width / 2
    return [(round(x), round(y)) for x, y in ((a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy),
                                              (b[0] - ox, b[1] - oy), (a[0] - ox, a[1] - oy))]


def tiles_of(shape, bucket):
    """[(fill, border polygons)] of the left and the right half of a node, each
    around its centre. Two tiles: Chrome's rasterizer paints a glyph wider than
    256px after the smaller ones, which would bury the text under it."""
    w, h = G.size(shape, bucket)
    outline = G.outline(shape, bucket)
    half = len(G.sides(shape, bucket)[0])

    def halves(ring):
        """The left and the right path of an outline, from a seam across the middle."""
        seam = G.TILE_SEAM
        left = [(seam, ring[0][1]), *ring[1:half + 1], (seam, ring[half + 1][1])]
        right = [(-seam, ring[half + 1][1]), *ring[half + 2:], (-seam, ring[0][1])]
        return left, right

    def ring(a, b):
        return [outer + inner[::-1] for outer, inner in zip(halves(a), halves(b))]

    fills = halves(outline)
    borders = [[piece] for piece in ring(outline, inset(outline, G.BORDER))]
    if shape == "double":
        for side, piece in zip(borders, ring(inset(outline, G.RING), inset(outline, G.RING + G.BORDER))):
            side.append(piece)
    elif shape == "end":
        borders[1].append(inset(outline, G.RING))  # the disc whole, painted last: no seam
    elif shape == "subroutine":
        for side, x in zip(borders, (-w + G.BAR, w - G.BAR)):
            side.append(rect(x - G.BORDER // 2, -h + 4, x + G.BORDER // 2, h - 4))
    elif shape == "cylinder":
        # The front of the lid.
        for side, (a, b) in zip(borders, ((180, 270), (270, 360))):
            points = G._arc(0, h - G.CAP, w, G.CAP, a, b)
            side.append(points + [(x, y - G.BORDER) for x, y in reversed(points)])
    return list(zip(fills, borders))


class Builder:
    def __init__(self, direction, buckets):
        self.classes = range(buckets)  # width classes: as many as node widths
        self.frames = [G.Frame(direction, w) for w in self.classes]
        self.frame = self.frames[0]
        self.font = Font(SCALE)
        self.add = self.font.add
        self.bends = {LINE: {}, G.THICK: {}}  # width -> piece -> its corners, for `bend`
        self.twins = {w: {} for w in self.classes[1:]}  # width -> {narrow glyph: its twin}
        self.styled = {}                      # line piece -> its dotted and thick twins

    # ---- glyphs that depend on the width ------------------------------------
    def sized(self, name, spec, make):
        """A glyph made from spec(frame), with a twin for each width that differs.
        `make` returns the styles it drew, whose twins differ alike."""
        narrow = spec(self.frames[0])
        styles = make(name, narrow) or ["solid"]
        for w in self.classes[1:]:
            wide = spec(self.frames[w])
            if wide != narrow:
                make(f"{name}_w{w}", wide)
                for style in styles:
                    suffix = STYLE_SUFFIX[style]
                    self.twins[w][name + suffix] = f"{name}_w{w}{suffix}"
        return name

    def widths(self, name):
        """A glyph and its twins, with their width class."""
        return [(name, 0)] + [(self.twins[w][name], w) for w in self.classes[1:] if name in self.twins[w]]

    def variants(self, name):
        """A glyph and its style twins."""
        return [name, *self.styled.get(name, ())]

    # ---- lines --------------------------------------------------------------
    def wire(self, name, spec):
        """A piece of a line, with its dotted and thick twins. `spec(frame)` gives
        (strokes, turns) in (u, v): strokes ((u0, v0), (u1, v1)) along one axis
        and turns (u, v, su, sv, radius) with their arms."""
        def make(glyph, made):
            strokes, turns = made
            ends = [(self.frame.xy(*a), self.frame.xy(*b)) for a, b in strokes if a != b]

            def draw(width):
                return [vline(x0, y0, y1, width) if x0 == x1 else hline(x0, x1, y0, width)
                        for (x0, y0), (x1, y1) in ends]

            corners = [(*self.frame.xy(u, v), *self.frame.xy(su, sv), r) for u, v, su, sv, r in turns]
            names = [glyph, f"{glyph}d", f"{glyph}t"]
            if ends:
                self.font.colored(glyph, [(draw(LINE), BLACK)])
                dashed(self.font, glyph, G.DASH, G.PERIOD, LINE)
                self.font.colored(names[2], [(draw(G.THICK), BLACK)])
            else:
                for each in names:
                    self.add(each)
            self.styled[glyph] = names[1:]
            if corners:
                for each, width in zip(names, (LINE, LINE, G.THICK)):
                    self.bends[width][each] = corners
            return list(STYLES)

        return self.sized(name, spec, make)


def glyphs_and_rules(direction, shapes, buckets):
    """The font of `shapes`, its nodes as wide as the first `buckets` of `G.BUCKETS`."""
    b = Builder(direction, buckets)
    font, add, frame = b.font, b.add, b.frame
    ports, stem = frame.ports, frame.stem
    boxes = [(shape, n) for shape in shapes for n in range(buckets)]

    # ---- input characters ---------------------------------------------------
    draw = text_outlines(SCALE)

    def text_glyph(name, ch, size=1.0):
        pen = TTGlyphPen(None)
        draw(pen, ch, 0, 0, size)
        return font.inked(add(name, pen=pen))

    def char(c):
        return f"ch{ord(c)}"

    chars, small = [], []
    for ch in TEXT_CHARS:
        chars.append(text_glyph(char(ch), ch))
        small.append(text_glyph(f"sc{ord(ch)}", ch, G.SMALL))
        font.cmap[ord(ESCAPES.get(ch, ch))] = char(ch)
    opq, clq, bar, brk = (add(n) for n in ("opq", "clq", "barq", "brkq"))
    font.cmap.update({ord("["): opq, ord("]"): clq, ord("|"): bar, ord("^"): brk})
    font.cmap[ord(PAD_CHAR)] = add("pad")  # after `;`: see `padding` in dsl.js

    # ---- visible parts ------------------------------------------------------
    colours = [None, *range(CLASSES + 1)]  # the theme's, white and the classes
    halves = {box: tiles_of(*box) for box in boxes}

    tiles, rest = {}, {}  # (shape, bucket, colour) -> its left and its right half
    for s, n in boxes:
        for side, made in enumerate((tiles, rest)):
            fill, border = halves[s, n][side]
            name = f"{'r_' * side}n_{s}{n}"
            # A pseudostate is ink and white, and so is a white one.
            paints = ((NODE_LINE if s in SOLID else WHITE, NODE_LINE) if s in G.PSEUDO else
                      (NODE_FILL, NODE_BORDER))
            plain = made[s, n, None] = font.colored(f"{name}_None", [([fill], paints[0]), (border, paints[1])])
            made[s, n, 0] = plain if s in G.PSEUDO else font.recolored(f"{name}_0", plain, (WHITE, NODE_LINE))
            for c in range(1, CLASSES + 1):
                made[s, n, c] = font.recolored(f"{name}_{c}", plain, (TINT + c - 1, STRONG + c - 1))
    TILES = {(s, n): list(dict.fromkeys(tiles[s, n, c] for c in colours)) for s, n in boxes}

    # ---- the pieces of the lines ----------------------------------------------

    def along_u(name, spec):
        """A run along u at v = 0; spec(f) gives (from, to)."""
        def made(f):
            u0, u1 = spec(f)
            return ([((u0, 0), (u1, 0))], [])

        return b.wire(name, made)

    def across(name, spec):
        """A run along v at u = 0; spec(f) gives (from, to, turns)."""
        def made(f):
            v0, v1, turns = spec(f)
            return ([((0, v0), (0, v1))], turns)

        return b.wire(name, made)

    def num(v):
        return f"m{-v}" if v < 0 else str(v)

    def sign(v):
        return 1 if v > 0 else -1

    # A marked source end leaves at `stem`; `side` is that offset.
    side = {False: 0, True: stem}
    MK = (False, True)

    # From the far side of the source to the end of its rank. {name: glyph}
    trunks, trunk_from = {}, {}
    for marked in MK:
        for box in boxes:
            def start(f, box=box, marked=marked):
                return f.reach(*box, side[marked], far=True) + (G.ARROW if marked else 0)

            key = tuple(start(f) for f in b.frames)
            if (key, marked) not in trunks:
                name = f"trunk{len(trunks)}"
                trunks[key, marked] = along_u(name, lambda f, start=start: (start(f), max(start(f), f.column // 2)))
                trunk_from[name] = (start, marked)
            trunk_from[box, marked] = trunks[key, marked]
    # From the last lane's side of the rank to the marker at the target.
    tips, tip_to = {}, {}
    offsets = [0, *sorted({o for group in ports.values() for o in group})]

    def joining(name, end, o):
        """A last run that leaves its port for the middle of a small node."""
        def made(f):
            r, toward = min(BEND, abs(o) // 2), -sign(o)
            turn = end(f) - r - 8
            return ([((-(f.column // 2) - f.tail + BEND, 0), (turn - r, 0)),
                     ((turn, toward * r), (turn, -o - toward * r)), ((turn + r, -o), (end(f), -o))],
                    [(turn, 0, -1, toward, r), (turn, -o, 1, -toward, r)])

        return b.wire(name, made)

    for o in offsets:
        for box in boxes:
            point = box[0] in G.POINTS

            def end(f, box=box, o=0 if point else o):
                return -f.reach(*box, o) - G.ARROW

            joins = point and o != 0
            key = (tuple(end(f) for f in b.frames), o, joins)
            if key not in tips:
                name = f"tip{len(tips)}"
                tips[key] = joining(name, end, o) if joins else along_u(name, lambda f, end=end: (
                    -(f.column // 2) - f.tail + BEND, max(end(f), -(f.column // 2) - f.tail + BEND)))
                tip_to[name] = (end, -o if joins else 0)  # where its marker goes
            tip_to[box, o] = tips[key]

    def marker(name, kind, at_source):
        """A marker from the origin along u, its point at the far end; at a source
        it points back to the origin."""
        L, half = G.ARROW, G.ARROW_HALF

        def turn(points, outer=True):
            """Clockwise, TrueType's outer direction; the inside of a ring the other way."""
            area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
            return points if (area < 0) == outer else points[::-1]

        def xy(u, v):
            return frame.xy(L - u if at_source else u, v)

        if kind == "arrow":
            polygons = [turn([xy(0, -half), xy(0, half), xy(L, 0)])]
        elif kind == "cross":
            polygons = [turn(stroke(xy(12, -half), xy(L, half), LINE)), turn(stroke(xy(12, half), xy(L, -half), LINE)),
                        turn(stroke(xy(0, 0), xy(L, 0), LINE))]
        else:
            radius = half + 4
            centre = xy(L - radius, 0)
            polygons = [turn(G._arc(*centre, radius, radius, 0, 360, 16)[:-1]),
                        turn(G._arc(*centre, radius - 10, radius - 10, 0, 360, 16)[:-1], outer=False),
                        turn(stroke(xy(0, 0), xy(L - 2 * radius + 4, 0), LINE))]
        return font.colored(name, [(polygons, BLACK)])

    heads = {None: along_u("head_none", lambda f: (0, G.ARROW)),
             **{kind: marker(f"head_{kind}", kind, False) for kind in MARKS[1:]}}
    tails = {kind: marker(f"tail_{kind}", kind, True) for kind in MARKS[1:]}

    V1 = {(n, m): along_u(f"V1_{n}_{int(m)}", lambda f, n=n: (f.column // 2, f.column // 2 + G.HEAD + n * G.LANE - BEND))
          for n in CUM for m in MK}
    FULL = {n: along_u(f"FULL_{n}", lambda f, n=n: (f.column // 2, f.column // 2 + G.HEAD + n * G.LANE + BEND))
            for n in CUM}
    VL = {(j, m): along_u(f"VL_{j}_{int(m)}", lambda f, j=j: (f.column // 2, f.column // 2 + G.HEAD + j * G.LANE - BEND))
          for j in K for m in MK}
    # The jog of an edge between neighbouring ranks, `ds` half pitches across:
    # up to short of the target's column, then to its port `o`.
    Hl = {(ds, m): across(f"H_{num(ds)}_{int(m)}", lambda f, ds=ds, m=m: (
        0, ds * f.half_pitch - side[m] - sign(ds) * f.short, [(0, 0, -1, sign(ds), BEND)]))
          for ds in DS if ds for m in MK}

    def bent(o, m):
        """A jog within one column, from the stem to the port."""
        def spec(f):
            dv = o - side[m]
            r = min(BEND, abs(dv) // 2)
            return (sign(dv) * r, dv - sign(dv) * r, [(0, 0, -1, sign(dv), r), (0, dv, 1, -sign(dv), r)])

        return across(f"H0_{num(o)}_{int(m)}", spec)

    H0 = {(o, m): bent(o, m) for o in offsets if o for m in MK}
    Ho = {(s, o): across(f"Ho_{num(s)}_{num(o)}", lambda f, s=s, o=o: (
        0, s * f.short + o - s * BEND, [(0, s * f.short + o, 1, -s, BEND)]))
          for s in (1, -1) for o in offsets if o}
    # A long edge: to the margin line v = 0, on to its channel, along it, and back.
    HA = {(s, m): across(f"HA_{s}_{int(m)}", lambda f, s=s, m=m: (
        -BEND, -f.across(s) - side[m], [(0, 0, -1, -1, BEND)])) for s in SLOTS for m in MK}
    UP = (False, True)  # an edge that runs back: up its channel
    HB = {(k, up): across(f"HB_{k}_{int(up)}", lambda f, k=k, up=up: (
        0, f.channel(k) + BEND, [(0, f.channel(k), -1 if up else 1, 1, BEND)])) for k in K for up in UP}
    VCa = {j: along_u(f"VC_{num(j)}", lambda f, j=j: (
        (1 if j > 1 else -1) * BEND, (j - 1) * (f.column + f.base) - (1 if j > 1 else -1) * BEND)) for j in LONG}
    ROOM = 2 * MAX_EDGES + 8
    VCn = [*((n, False) for n in range(ROOM + 1)), *((-n, True) for n in range(ROOM + MAX_EDGES + 1))]
    VCb = {(n, up): along_u(f"VN_{num(n)}_{int(up)}", lambda f, n=n, s=-1 if up else 1: (
        -s * BEND, n * G.LANE - s * BEND)) for n, up in VCn}
    HC = {(k, up): across(f"HC_{k}_{int(up)}", lambda f, k=k, up=up: (
        BEND, -f.channel(k), [(0, 0, 1 if up else -1, 1, BEND)])) for k in K for up in UP}
    HDl = {s: across(f"HD_{s}", lambda f, s=s: (0, f.across(s) - f.short, [])) for s in SLOTS}
    HDo = {o: across(f"HE_{num(o)}", lambda f, o=o: (0, f.short + o - BEND, [(0, f.short + o, 1, -1, BEND)]))
           for o in offsets if o}
    V2 = {(l, o): along_u(f"V2_{l}_{num(o)}", lambda f, l=l: (
        -(f.column // 2) - f.tail - l * G.LANE + BEND, -(f.column // 2) - f.tail + BEND))
          for l in K for o in offsets}

    # Edge labels: a grey box, on the last run of their line.
    def label_centre(f, n, m, j, o):
        width = n * G.SMALL_CHAR + 2 * G.LABEL_PAD
        if f.down:  # two ports side by side take two levels
            return f.xy(-(f.column // 2) - 60 - max(j, 0) % 2 * 100, o)
        return f.xy(-(f.column // 2) - 30 - width // 2 - (j % 2 * 200 if m > 4 else 0), o)

    LB, label_at = {}, {}
    EDGE_N = range(1, MAX_EDGE_LABEL + 1)
    for n in EDGE_N:
        for m, j in [(1, -1), *PORTS]:  # (1, -1) is the straight line's port
            o = 0 if j < 0 else ports[m][j]

            def make(glyph, centre, n=n):
                (x, y), half = centre, (n * G.SMALL_CHAR) // 2 + G.LABEL_PAD
                high = 42 if frame.down else 30
                font.colored(glyph, [([rect(x - half, y - high, x + half, y + high)], LABEL_FILL)])
                label_at[glyph] = (x - n * G.SMALL_CHAR // 2, y - G.LABEL_DOWN)

            LB[n, m, j] = b.sized(f"lb_{n}_{m}_{num(j)}",
                                  lambda f, n=n, m=m, j=j, o=o: label_centre(f, n, m, j, o), make)

    # ---- positions ------------------------------------------------------------
    place = {}  # glyph -> its position, or offset from the one it hangs on

    def positioned(name, at):
        def make(glyph, point):
            add(glyph)
            place[glyph] = point

        return b.sized(name, at, make)

    Mr = {r: positioned(f"Mr{r}", lambda f, r=r: f.xy(f.centre(r, 0), 0)) for r in RANKS}
    Mc = {c: positioned(f"Mc{c}", lambda f, c=c: f.xy(c * G.LANE, 0)) for c in CUM}
    Cp = {s: positioned(f"Cp{s}", lambda f, s=s: f.xy(0, f.across(s))) for s in SLOTS}

    # The margin before the chart, and the end of it: base glyphs. A chart that
    # runs across is as long as its last rank and its lanes, added up.
    def base(name, spec):
        def make(glyph, advance):
            add(glyph, advance=advance, base=True)

        return b.sized(name, spec, make)

    # Placeholders are marks, so that lookups can pass them; what they become are base glyphs.
    mgq, mgq2, stopq, stopq2 = (add(n) for n in ("mgq", "mgq2", "stopq", "stopq2"))
    end_rank = lambda f, r: f.length(r, 0)
    if frame.down:
        margin = {k: base(f"mg{k}", lambda f, k=k: G.MARGIN + k * G.LANE) for k in LANES}
        stop = {n: base(f"stop{n}", lambda f, n=n: 2 * n * f.half_pitch + G.MARGIN) for n in COUNT}
    else:
        ranked = {r: base(f"len{r}", lambda f, r=r: end_rank(f, r)) for r in RANKS}
        laned = {c: base(f"lan{c}", lambda f, c=c: c * G.LANE) for c in CUM}
        zero = base("zero", lambda f: 0)

    # ---- registers ------------------------------------------------------------
    fea = Features(font)
    regs = Registers(fea, add)
    family, every, rule, lookup = regs.family, regs.every, regs.rule, regs.lookup
    copy, combine, count, maximum, announce = regs.copy, regs.combine, regs.count, regs.maximum, regs.announce
    cls = fea.cls

    node = {(e, s): add(f"node{e}_{s}") for e in E for s in shapes}
    col = {c: add(f"col{c}") for c in range(CLASSES + 1)}
    # An edge: from the node it names (`f`), or back to it (`b`); `l` with a label.
    refs = {(kind, x): add(f"{kind}ref{x}") for kind in ("f", "b", "fl", "bl") for x in E}
    R = {(e, v): add(f"R{e}_{v}") for e in E for v in range(e + 1)}
    orgq = add("orgq")
    pend = family("pend", RANKS)
    O = {(r, i): add(f"O{r}_{i}") for r in RANKS for i in E}
    mq, m2q, cq, ncq = add("mq"), add("m2q"), add("cq"), add("ncq")
    shq = family("shq_", shapes)
    tsq = add("tsq")
    LINE_N = range(1, G.BUCKETS[buckets - 1][0] + 1)
    ts, tu, tl = ({n: add(f"{kind}{n}") for n in LINE_N} for kind in ("ts", "tu", "tl"))
    # The values of a node, one family each; `vq` is replaced by the node's copy.
    vMr, vMc, vS, vB = (family(n, E) for n in ("vMr", "vMc", "vS", "vB"))
    MRv = {x: family(f"MRv{x}_", RANKS) for x in E}
    MCv = {x: family(f"MCv{x}_", CUM) for x in E}
    Sv = {x: family(f"Sv{x}_", SLOTS) for x in E}
    Bv = {x: family(f"Bv{x}_", boxes) for x in E}

    # What an edge asks of the node it names, as its source (`s`) or target (`d`)...
    asks = {name: family(f"ask{name}", E) for name in ("Rs", "Rd", "Qs", "Qd", "Ss", "Sd", "Bs", "Bd", "Mr", "Mc", "C")}
    # ...and of its own node, in the other role.
    own = {name: add(f"own{name}") for name in ("Rs", "Rd", "Qs", "Qd", "Ss", "Sd", "Bs", "Bd", "Mr", "Mc", "C")}
    spq, dlq, linq, lvq, ckq, cmq, nq, n2q, dsq = (
        add(n) for n in ("spq", "dlq", "linq", "lvq", "ckq", "cmq", "nq", "n2q", "dsq"))
    drawn = ["trq", "hsq", "q1", "q2", "q2o", "q3", "q4", "q4n", "q5", "q6", "q6o"]
    trq, hsq, q1, q2, q2o, q3, q4, q4n, q5, q6, q6o = (add(n) for n in drawn)
    ending = [add(n) for n in ("v2q", "tpq", "thq")]
    v2q, tpq, thq = ending
    elq = add("elq")
    els = family("els", EDGE_N)

    sr, dr = family("sr", RANKS), family("dr", RANKS)
    cv, cw = family("cv", CUM), family("cw", CUM)
    ss, st = family("ss", SLOTS), family("st", SLOTS)
    bs, bt = family("bs", boxes), family("bt", boxes)
    span = family("span", SPANS)
    port = family("port", PORTS)
    port0 = add("port0")
    sty = {s: add(f"sty_{s}") for s in STYLES}
    am = {m: add(f"am_{m}") for m in MARKS}   # the marker at the source
    bm = {m: add(f"bm_{m}") for m in MARKS}   # at the target
    backq = add("backq")

    wc = [add(f"wc{w}") for w in b.classes]
    sp = {(n, r): add(f"sp{n}{r}") for r in RANKS for n in SPINE}
    sp["cu", G.RANKS] = add("spcu_total")
    htq = family("htq", RANKS)

    # ---- parse ----------------------------------------------------------------
    # The codes of an edge, after its `|`: port, style, markers, `<` if it runs back.
    fea.lookup([f" sub {bar} {char(PORT_CODES[n])}' by {port[p]};" for n, p in enumerate(PORTS)])
    fea.lookup([f" sub {cls(list(port.values()))} {char(mark)}' by {sty[s]};" for s, mark in STYLES.items()])
    fea.lookup([f" sub {cls(list(sty.values()))} {char(mark)}' by {am[m]};" for m, mark in MARKERS.items()])
    fea.lookup([f" sub {cls(list(am.values()))} {char(mark)}' by {bm[m]};" for m, mark in MARKERS.items()])
    ends = cls(list(bm.values()))
    fea.lookup([f" sub {ends} {char('<')}' by {backq};"])
    fea.lookup([f" sub {before} {char(LETTERS[x])}' {char(':')}' by {refs[kind, x]};"
                for before, kind in ((ends, "fl"), (backq, "bl")) for x in E])
    fea.lookup([f" sub {before} {char(LETTERS[x])}' by {refs[kind, x]};"
                for before, kind in ((ends, "f"), (backq, "b")) for x in E])

    # A colour before a node's header, then the header.
    node_letters = cls([char(letter) for letter in LETTERS])
    heading = [opq, *(f"{char(mark)} {opq}" for mark in shapes.values() if mark)]
    fea.lookup([f" sub {char(FLOW_MARKS[c])}' {node_letters} {after} by {col[c]};" for c in col for after in heading])
    fea.lookup([f" sub {' '.join([char(LETTERS[e]), *([char(mark)] if mark else []), opq])} by {node[e, s]};"
                for e in E for s, mark in shapes.items()])
    fea.lookup([f" sub {clq} {char(';')}' by {stopq};"])
    # Placeholders after everything, which gather what only the end of the text knows.
    endn, endi, endv = ([add(f"end{kind}{r}") for r in RANKS] for kind in "niv")
    endc = add("endc")
    tails_of = {**{endn[r]: E for r in RANKS}, **{endi[r]: K for r in RANKS}, **{endv[r]: K for r in RANKS}, endc: K}
    fea.lookup([f" sub {stopq} by {stopq}{'' if frame.down else ' ' + stopq2} {' '.join([*endn, *endi, *endv, endc])};"])

    spine = [*([] if direction != "RL" else [mgq2]), mgq, wc[0],
             *(sp[n, r] for r in RANKS for n in SPINE), sp["cu", G.RANKS], *htq.values()]
    # The spine comes after the colours: it holds base glyphs, which no lookup passes.
    spineq = add("spineq")
    fea.lookup([" sub {} by {};".format(g, " ".join(
        ([spineq] if e == 0 else []) + [R[e, 0], orgq, mq, m2q, cq, ncq, vMr[e], vMc[e], vS[e], vB[e], shq[s], tsq]))
                for (e, s), g in node.items()])
    fea.lookup([f" sub {spineq} by {' '.join(spine)};"])

    # ---- label lengths, to size the boxes and place the text ------------------
    text = cls(chars)
    closers = cls([bar, clq])
    for names, before, after in ((ts, tsq, closers), (tu, tsq, brk), (tl, brk, closers)):
        fea.lookup([f" sub {before}' {' '.join([text] * n)} {after} by {names[n]};" for n in LINE_N])

    def cell(kind, x):
        """The registers of an edge."""
        forward = kind[0] == "f"

        def value(name, source):
            mine = forward != source  # an edge's own node is its target, or running back its source
            key = name + ("s" if source else "d")
            return own[key] if mine else asks[key][x]

        values = [value("R", True), value("R", False), spq, value("Q", True), value("Q", False), dlq,
                  value("S", True), value("S", False), dsq, value("B", True), value("B", False),
                  linq, lvq, ckq, cmq, nq, n2q]
        named = [asks["Mr"][x], asks["Mc"][x], asks["C"][x]]
        mine = [own["Mr"], own["Mc"], own["C"]]
        head, tail = (named, mine) if forward else (mine, named)
        return [*values, *head, trq, hsq, q1, q2, q2o, q3, q4, q4n, q5, q6, q6o, *tail, *ending,
                *([elq] if "l" in kind else [])]

    for kind in ("f", "b", "fl", "bl"):
        fea.lookup([f" sub {refs[kind, x]} by {' '.join(cell(kind, x))};" for x in E])
    shrink = fea.lookup([one(a, z) for a, z in zip(chars, small)], into=[])
    fea.lookup([f" sub {cls([elq] + small)} {text}' lookup {shrink};"])
    small_text = cls(small)
    fea.lookup([f" sub {elq}' {' '.join([small_text] * n)} {closers} by {els[n]};" for n in els])

    # ---- ranks: rank = 1 + highest source rank, in declaration order ----------
    all_R = list(R.values())
    for e in E:
        for v in range(e):
            lower = [R[e, x] for x in range(v + 1)]
            more = cls([R[e, v + 1]] * len(lower)) if v else R[e, v + 1]
            lookup([f" rsub {cls(lower) if v else lower[0]}' {sr[v]} by {more};"], all_R + [sr[v]])
        lookup([rule([[R[e, v]]], asks["Rs"][e], sr[v]) for v in range(e + 1)],
               [R[e, v] for v in range(e + 1)] + [asks["Rs"][e]])
    for e in E:
        lookup([rule([[R[e, v]]], asks["Rd"][e], dr[v]) for v in range(e + 1)],
               [R[e, v] for v in range(e + 1)] + [asks["Rd"][e]])
    for name, out in (("Rd", dr), ("Rs", sr)):
        lookup([rule([[R[e, v] for e in E if e >= v]], own[name], out[v]) for v in RANKS], all_R + [own[name]])

    # ---- columns: the number of earlier nodes of the same rank ----------------
    lookup([rule([[R[e, r] for e in E if e >= r]], orgq, pend[r]) for r in RANKS], all_R + [orgq])
    for r in RANKS:
        count([O[r, i] for i in E], pend[r])
    all_O = list(O.values())
    at_rank = {r: [O[r, i] for i in E] for r in RANKS}
    cqr = {(r, i): add(f"cqr{r}_{i}") for r in RANKS for i in E}
    mqr = family("mqr", RANKS)
    nm = {r: family(f"nm{r}_", E) for r in RANKS}
    lookup([rule([at_rank[r]], mq, Mr[r]) for r in RANKS], all_O + [mq])
    lookup([rule([at_rank[r]], m2q, mqr[r]) for r in RANKS], all_O + [m2q])
    lookup([rule([[O[r, i]]], cq, cqr[r, i]) for r in RANKS for i in E], all_O + [cq])
    lookup([rule([[O[r, i]]], ncq, nm[r][i]) for r in RANKS for i in E], all_O + [ncq])

    # ---- the spine: nodes and width of each rank ------------------------------
    sn = {r: family(f"sn{r}_", COUNT) for r in RANKS}
    mx = {r: family(f"mx{r}_", COUNT) for r in RANKS}
    # The last number of a count, brought to the end of the text and from there to
    # its start: `ends` are the placeholders after everything.
    def last(counters, placeholder, at, out, none):
        """`placeholder`, in the spine, becomes out[n] for the last counters[n], else `none`."""
        copy(counters, at, {n: ends_of[at, n] for n in counters})
        announce(placeholder, {n: ends_of[at, n] for n in counters}, out)
        lookup([rule([], placeholder, none)], [placeholder])

    ends_of = {}
    for at, numbers in tails_of.items():
        for n in numbers:
            ends_of[at, n] = add(f"z{at}_{n}")
    for r in RANKS:
        last(nm[r], sp["cn", r], endn[r], {i: sn[r][i + 1] for i in E}, sn[r][0])
    # The highest rank in use: of the chart's length.
    top = family("top", RANKS)
    for r in RANKS:
        lookup([rule([[sn[r][n] for n in COUNT[1:]]], htq[r], top[r])], [*sn[r].values(), htq[r]])
    maximum(list(top.values()))
    # The widest rank, and by it each rank's offset in half pitches.
    for r in RANKS:
        copy(sn[r], sp["mx", r], mx[r])
    lookup([f" rsub {cls([mx[r][a] for a in range(z)])}' {mx[r + 1][z]} by {cls([mx[r][z]] * z)};"
            for r in RANKS[:-1] for z in COUNT[1:]], every(mx.values()))
    widest = {n: mx[0][n] for n in COUNT[1:]}
    wd = family("wd", widest)
    off = {r: family(f"off{r}_", E) for r in RANKS}
    for r in RANKS:
        copy(widest, sp["wd", r], wd)
        combine(wd, sn[r], sp["off", r], off[r], lambda m, n: m - n)

    # ---- the spine: lanes above each rank -------------------------------------
    aqr = family("aqr", RANKS)
    lc = {d: family(f"lc{d}_", K) for d in RANKS}
    copy(dr, linq, aqr)
    for d in RANKS:
        count([lc[d][l] for l in K], aqr[d])
    combine(sr, dr, spq, span, lambda a, d: d - a)
    spans = list(span.values())
    long_span = [span[j] for j in LONG]
    dqr = family("dqr", RANKS)
    near, skipq = add("near"), add("skipq")
    combine(sr, span, lvq, {**dqr, "near": near}, lambda a, j: a if j != 1 else "near")
    far = {r: family(f"far{r}_", K) for r in RANKS}
    for r in RANKS:
        count([far[r][j] for j in K], dqr[r])
    lookup([rule([long_span], ckq, skipq), rule([[span[1]]], ckq, near)], [*spans, ckq])
    chan = family("chan", K)
    cm = family("cm", K)
    count([chan[k] for k in K], skipq)
    copy(chan, cmq, cm)
    na = {d: family(f"na{d}_", LANES) for d in RANKS}
    nd = {d: family(f"nd{d}_", LANES) for d in RANKS}
    bands = {d: family(f"Bd{d}_", LANES) for d in RANKS}  # into a rank and leaving the one above: apart
    cu = {d: family(f"cu{d}_", CUM) for d in range(G.RANKS + 1)}
    for r in RANKS:
        last(lc[r], sp["in", r], endi[r], {l: na[r][l + 1] for l in K}, na[r][0])
        last(far[r], sp["lv", r], endv[r], {j: nd[r][j + 1] for j in K}, nd[r][0])
    copy(na[0], sp["cu", 0], {n: cu[0][frame.lanes_before(n)] for n in LANES})
    for r in RANKS[1:]:
        combine(na[r], nd[r - 1], sp["bd", r], bands[r], lambda a, z: a + z, tag=f"sum{r}")
        combine(bands[r], cu[r - 1], sp["cu", r], cu[r], lambda z, c: c + z, tag=f"run{r}")
    combine(nd[G.RANKS - 1], cu[G.RANKS - 1], sp["cu", G.RANKS], cu[G.RANKS], lambda z, c: c + z, tag="total")

    # ---- node positions and values --------------------------------------------
    for r in RANKS:
        lookup([rule([[cu[r][c]]], mqr[r], Mc[c]) for c in CUM], [*cu[r].values(), mqr[r]])
        lookup([rule([[off[r][o]]], [cqr[r, i] for i in E], [Cp[min(o + 2 * i, SLOTS[-1])] for i in E]) for o in off[r]],
               [*off[r].values(), *(cqr[r, i] for i in E)])
    for x in E:
        copy(Mr, vMr[x], MRv[x])
        copy(Mc, vMc[x], MCv[x])
        copy(Cp, vS[x], Sv[x])

    # ---- boxes ------------------------------------------------------------------
    size_of = lambda names, ok: [g for n, g in names.items() if ok(G.bucket("x" * n))]
    for s, g in shq.items():
        rules = []
        for n in reversed(range(buckets)):
            exact, up_to = (lambda m, n=n: m == n), (lambda m, n=n: m <= n)
            out = [tiles[s, n, None]]
            for first, second in ((size_of(tu, exact), size_of(tl, up_to)), (size_of(tu, up_to), size_of(tl, exact))):
                rules.append(f" sub {g}' {cls(first)} {cls(second)} by {out[0]};")
            rules.append(f" sub {g}' {cls(size_of(ts, exact))} by {out[0]};")
        lookup(rules, [*shq.values(), *ts.values(), *tu.values(), *tl.values()])
    for x in E:
        lookup([fea.sub("", [vB[x]], [Bv[x][box]], ahead=cls(made)) for box, made in TILES.items()],
               [vB[x], *tiles.values()])
    all_tiles = list(dict.fromkeys(tiles.values()))
    # A node's colour, which stands before all of it, paints its box.
    plain = [tiles[s, n, None] for s, n in boxes]
    lookup([fea.sub(col[c], plain, [tiles[s, n, c] for s, n in boxes]) for c in col], [*col.values(), *all_tiles])
    # The widest node picks the chart's width.
    for w in reversed(b.classes[1:]):
        wide = [g for (s, n), made in TILES.items() if G.wide_class(s, n) == w for g in made]
        fea.lookup([f" rsub {wc[0]}' {cls(wide)} by {wc[w]};"], see=[wc[0], *wide])

    # ---- the chart's margin and end -------------------------------------------
    total = cu[G.RANKS]
    if frame.down:
        last(cm, mgq, endc, {k: margin[k + 1] for k in K}, margin[0])
        copy(widest, stopq, {n: stop[n] for n in widest})
    elif direction == "LR":
        lookup([rule([], mgq, zero)], [mgq])
        copy(total, stopq2, laned)  # first: what `stopq` becomes is a base, which a lookup cannot pass
        copy(top, stopq, ranked)
    else:  # RL: every u is left of the end of the margin
        announce(mgq2, total, laned)  # first: it looks past `mgq`, which becomes a base
        announce(mgq, top, ranked)
        lookup([rule([], stopq, zero), rule([], stopq2, zero)], [stopq, stopq2])

    # ---- edges: values, then the pieces of each line ----------------------------
    node_level = {"Qs": (MCv, cv), "Qd": (MCv, cw), "Ss": (Sv, ss), "Sd": (Sv, st), "Bs": (Bv, bs), "Bd": (Bv, bt),
                  "Mr": (MRv, Mr), "Mc": (MCv, Mc), "C": (Sv, Cp)}
    for name, (values, out) in node_level.items():
        for x in E:
            copy(values[x], asks[name][x], out)
        copy({v: [values[x][v] for x in E] for v in out}, own[name], out)
    dl = family("dl", range(-CUM[-1], CUM[-1] + 1))
    combine(cv, cw, dlq, dl, lambda a, z: z - a)
    nn, n2 = family("nn", range(-CUM[-1] - MAX_EDGES, CUM[-1] + 1)), family("n2_", range(-CUM[-1] - 2 * MAX_EDGES,
                                                                                        CUM[-1] + 1))
    combine(dl, {l: [lc[d][l] for d in RANKS] for l in K}, nq, nn, lambda n, l: n - l)
    combine(nn, {j: [far[r][j] for r in RANKS] for j in K}, n2q, n2, lambda n, j: n - j)
    ds = family("ds", DS)
    combine(ss, st, dsq, ds, lambda a, z: z - a)

    marks = {False: [am[None]], True: [am[m] for m in MARKS[1:]]}
    all_am = list(am.values())
    all_ports = {**port, (1, -1): port0}
    offset_of = lambda key: 0 if key[1] < 0 else ports[key[0]][key[1]]
    near_span = [span[1]]
    # A lone, unmarked edge between neighbouring ranks and one column runs straight.
    lookup([f" sub {port[1, 0]}' {am[None]} {span[1]} {ds[0]} by {port0};"],
           [port[1, 0], *all_am, *spans, *ds.values()])

    def held(source, placeholder, tag):
        """Copy the value of the nearest of `source` into a placeholder."""
        made = {v: add(f"{tag}_{v}") for v in range(len(source))}
        copy(dict(enumerate(source.values())), placeholder, made)
        return dict(zip(source, made.values()))

    # Source end: the trunk and its marker, and the first run.
    for marked in MK:
        lookup([rule([marks[marked], [bs[box]]], trq, trunk_from[box, marked]) for box in boxes],
               [*all_am, *bs.values(), trq])
    lookup([rule([[am[m]]], hsq, tails[m]) for m in MARKS[1:]], [*all_am, hsq])
    lookup([rule([[port0], [nn[n]]], q1, FULL[n]) for n in CUM if n in nn], [port0, *port.values(), *nn.values(), q1])
    for marked in MK:
        lookup([rule([marks[marked], [span[1]], [nn[n]]], q1, V1[n, marked]) for n in CUM],
               [*all_am, *spans, *nn.values(), q1])
        lookup([rule([marks[marked], long_span, [far[r][j] for r in RANKS]], q1, VL[j, marked]) for j in K],
               [*all_am, *spans, *every(far.values()), q1])
        # Before the jog takes the placeholder of every edge.
        lookup([rule([marks[marked], long_span, [ss[s]]], q2, HA[s, marked]) for s in SLOTS],
               [*all_am, *spans, *ss.values(), q2])
    h2 = held(all_ports, q2, "hj")
    for marked in MK:  # one lookup of them all would overflow its offsets
        for first in range(0, len(DS), 8):
            lookup([rule([marks[marked], near_span, [ds[d]]], h2[key],
                         Hl[d, marked] if d else H0[offset_of(key), marked])
                    for d in DS[first:first + 8] for key in port], [*all_am, *spans, *ds.values(), *h2.values()])
    h3 = held(all_ports, q2o, "hk")
    lookup([rule([near_span, [ds[d] for d in DS if d * s > 0]], h3[key], Ho[s, offset_of(key)])
            for s in (1, -1) for key in port], [*spans, *ds.values(), *h3.values()])

    # The channel.
    ups, downs = [span[j] for j in LONG if j <= 0], [span[j] for j in LONG if j > 1]
    for up, group in ((True, ups), (False, downs)):
        lookup([rule([group, [chan[k]]], q3, HB[k, up]) for k in K], [*spans, *chan.values(), q3])
        lookup([rule([group, [chan[k]]], q5, HC[k, up]) for k in K], [*spans, *chan.values(), q5])
    lookup([rule([[span[j]]], q4, VCa[j]) for j in LONG], [*spans, q4])
    for up, group in ((True, ups), (False, downs)):
        lookup([rule([group, [n2[n]]], q4n, VCb[n, up]) for n, way in VCn if way == up and n in n2],
               [*spans, *n2.values(), q4n])
    lookup([rule([long_span, [st[s]]], q6, HDl[s]) for s in SLOTS], [*spans, *st.values(), q6])
    h4 = held(all_ports, q6o, "hl")
    lookup([rule([long_span], h4[key], HDo[offset_of(key)]) for key in port], [*spans, *h4.values()])

    # Target end.
    combine({l: [lc[d][l] for d in RANKS] for l in K}, all_ports, v2q, V2, lambda l, key: (l, offset_of(key)),
            tag="last")
    combine(bt, all_ports, tpq, {(box, o): tip_to[box, o] for box in boxes for o in offsets},
            lambda box, key: (box, offset_of(key)), tag="head")
    lookup([rule([[bm[m]]], thq, heads[m]) for m in MARKS], [*bm.values(), thq])
    for key, g in all_ports.items():
        lookup([rule([[g]], els[n], LB[n, key[0], key[1]]) for n in EDGE_N], [*all_ports.values(), *els.values()])

    # ---- styles: swap in the dotted and thick twins --------------------------
    for style in ("dotted", "thick"):
        at = list(STYLES).index(style) - 1
        solid = list(b.styled)  # also the empty ones: a wider chart's twin of one may have a line
        swapped = [b.styled[g][at] for g in solid]
        pieces = [g for name in solid for g in b.variants(name)]
        fea.lookup([fea.sub(cls([sty[style], *swapped]), solid, swapped)], see=[*sty.values(), *pieces])

    # ---- width: swap in the twins -----------------------------------------------
    for w in b.classes[1:]:
        # A margin stands before the width register, all other twins after it.
        margins = margin.values() if frame.down else [*ranked.values(), *laned.values()] if direction == "RL" else []
        before = [name for name in margins if name in b.twins[w]]
        narrow = [name for name in b.twins[w] if name not in before]
        wider = [b.twins[w][name] for name in narrow]
        if before:
            twins = [b.twins[w][name] for name in before]
            fea.lookup([fea.sub("", before, twins, ahead=wc[w])], see=[wc[w], *before])
        if narrow:
            fea.lookup([fea.sub(cls([wc[w], *wider]), narrow, wider)], see=[wc[w], *narrow, *wider])

    def sizes(glyphs):
        """The glyphs, their style twins and their width twins."""
        return list(dict.fromkeys(g for name in glyphs for v in b.variants(name) for g, _ in b.widths(v)))

    fea.lookup([f" sub {g} by {g} {right};" for g, right in dict(zip(tiles.values(), rest.values())).items()])

    # ---- positioning --------------------------------------------------------------
    fea.lookup([f" pos {g} <{place[g][0]} {place[g][1]} 0 0>;" for g in sizes(Mr.values())], into=fea.dist)

    def hang(marks_, bases):
        """Mark-to-mark: each of `marks_` {glyph: offset} follows one of `bases`."""
        name = f"@h{fea.count}"
        fea.text.extend(f"markClass {g} <anchor {-x} {-y}> {name};" for g, (x, y) in marks_.items())
        fea.lookup([f" pos mark {cls(bases)} <anchor 0 0> mark {name};"], see=[*bases, *marks_], into=fea.mkmk)

    Mrs, Mcs, Cps = sizes(Mr.values()), sizes(Mc.values()), sizes(Cp.values())
    hang({g: place[g] for g in Mcs}, Mrs)
    hang({g: place[g] for g in Cps}, Mcs)
    fea.attach(all_tiles, [(Cps, 0, 0)])
    fea.attach(list(dict.fromkeys(rest.values())), [(all_tiles, 0, 0)])
    for names, down in ((ts, G.TEXT_DOWN), (tu, G.LINES_DOWN[0]), (tl, G.LINES_DOWN[1])):
        for n, g in names.items():
            fea.attach([g], [(Cps, -n * CHAR // 2, -down)])
    fea.attach(chars, [([*ts.values(), *tu.values(), *tl.values()], 0, 0), (chars, CHAR, 0)])

    # A piece hangs with its origin on its line, `offset` across the node.
    def on_node(pieces):
        """`pieces`: {glyph: offset}."""
        hang({g: frame.xy(0, o) for name, o in pieces.items() for g in sizes([name])}, Cps)

    on_node({trunks[key]: side[key[1]] for key in trunks})
    on_node({g: side[m] for (n, m), g in V1.items()})
    on_node({g: 0 for g in FULL.values()})
    on_node({g: side[m] for (j, m), g in VL.items()})
    on_node({g: o for (l, o), g in V2.items()})
    on_node({g: o for (_, o, _), g in tips.items()})
    fea.attach(sizes(LB.values()), [(Cps, 0, 0)])

    def chain(marks_, bases):
        """Attach `marks_` where `bases` end. `bases`: {glyph: end(frame) in (u, v)}."""
        at = {}
        for name, end in bases.items():
            for v in b.variants(name):
                for g, w in b.widths(v):
                    at.setdefault(b.frames[w].xy(*end(b.frames[w])), []).append(g)
        fea.attach(sizes(marks_), [(list(dict.fromkeys(gs)), x, y) for (x, y), gs in at.items()])

    lane = lambda n: lambda f: (f.column // 2 + G.HEAD + n * G.LANE, 0)
    chain([*Hl.values(), *H0.values()], {g: lane(n) for (n, m), g in V1.items()})
    chain(Ho.values(), {g: (lambda f, d=d, m=m: (0, d * f.half_pitch - side[m] - sign(d) * f.short))
                        for (d, m), g in Hl.items()})
    chain(HA.values(), {g: lane(j) for (j, m), g in VL.items()})
    chain(HB.values(), {g: (lambda f, s=s, m=m: (0, -f.across(s) - side[m])) for (s, m), g in HA.items()})
    chain(VCa.values(), {g: (lambda f, k=k: (0, f.channel(k))) for (k, up), g in HB.items()})
    chain(VCb.values(), {g: (lambda f, j=j: ((j - 1) * (f.column + f.base), 0)) for j, g in VCa.items()})
    chain(HC.values(), {g: (lambda f, n=n: (n * G.LANE, 0)) for (n, up), g in VCb.items()})
    chain(HDl.values(), {g: (lambda f, k=k: (0, -f.channel(k))) for (k, up), g in HC.items()})
    chain(HDo.values(), {g: (lambda f, s=s: (0, f.across(s) - f.short)) for s, g in HDl.items()})
    chain(tails.values(), {name: (lambda f, start=trunk_from[name][0]: (start(f) - G.ARROW, 0))
                           for name in trunks.values()})
    chain(heads.values(), {name: (lambda f, at=tip_to[name]: (at[0](f), at[1])) for name in tips.values()})
    fea.attach(small, [([g], x, y) for g, (x, y) in label_at.items()] + [(small, G.SMALL_CHAR, 0)])
    # After the lookups that place the pieces.
    for width, bends in b.bends.items():
        bend(fea, bends, width, BLACK, "" if width == LINE else "t")
    return font, fea, b


def build(direction, kind="flowchart"):
    if kind == "flowchart":
        shapes, buckets, fonts, example = SHAPES, len(G.BUCKETS), FONTS, "checkout.mmd"
    else:
        shapes, buckets = state_shapes(direction in ("TD", "BT")), G.STATE_BUCKETS
        fonts, example = STATE_FONTS, "order-states.mmd"
    source = (ROOT / "examples" / example).read_text(encoding="utf-8")
    # The same example in the font's direction.
    source = (re.sub(r"flowchart \w+", f"flowchart {direction}", source) if kind == "flowchart" else
              source.replace("stateDiagram-v2", f"stateDiagram-v2\n  direction {direction.replace('TD', 'TB')}", 1))
    font, fea, b = glyphs_and_rules(direction, shapes, buckets)
    name = fonts[direction].stem
    compile_font(font, fea, fonts[direction], family=FAMILIES[kind, direction], ascent=b.frame.ascent,
                 example=text_of(source), demo_path=OUT / f"{name}.html", ink=INK, palette=COLORS)


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:  # a font a process
        list(pool.map(build, G.DIRECTIONS * len(KINDS), [kind for kind in KINDS for _ in G.DIRECTIONS]))
