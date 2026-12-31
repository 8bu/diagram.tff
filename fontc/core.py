"""Compiler core shared by the diagram fonts.

Glyph builder, feature (lookup) writer, text outlines, palette, font
serialisation and the demo page. Diagram rules live in their own modules.
"""
import base64
import html
import math
import re
import time
from pathlib import Path

from fontTools.colorLib.builder import buildCOLR, buildCPAL, populateCOLRv0
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables.otTables import PaintFormat

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build"
OUTLINES = ROOT / "assets" / "JetBrainsMono-Regular.ttf"

CHAR = 60                 # monospace advance of diagram text
LINE = 10                 # stroke width of rules and wires
# A line of every font, ascent and descent, design units. A diagram hangs far
# below it: line breaks in the text make the room (`tail` in dsl.js).
LINE_HEIGHT = 1000
BEND = 32                 # radius of a line's corners, where its segments are long enough

# Fill per class colour (Tailwind's 100), then the matching border (its 600): red,
# orange, amber, yellow, lime, green, emerald, teal, cyan, sky, blue, indigo,
# violet, purple, fuchsia, pink, rose, gray, slate (`dsl.js`).
TINTS = ["#FEE2E2", "#FFEDD5", "#FEF3C7", "#FEF9C3", "#ECFCCB", "#DCFCE7", "#D1FAE5", "#CCFBF1", "#CFFAFE",
         "#E0F2FE", "#DBEAFE", "#E0E7FF", "#EDE9FE", "#F3E8FF", "#FAE8FF", "#FCE7F3", "#FFE4E6", "#F3F4F6",
         "#F1F5F9"]
STRONGS = ["#DC2626", "#EA580C", "#D97706", "#CA8A04", "#65A30D", "#16A34A", "#059669", "#0D9488", "#0891B2",
           "#0284C7", "#2563EB", "#4F46E5", "#7C3AED", "#9333EA", "#C026D3", "#DB2777", "#E11D48", "#4B5563",
           "#475569"]
# Mermaid's default erDiagram theme: fill and border of the entities, in turn.
THEME_FILLS = ["#FDF4FF", "#F0FDFA", "#FFF7ED", "#ECFEFF", "#F0FDF4", "#F5F3FF",
               "#FEF2F2", "#FEFCE8", "#EEF2FF", "#F7FEE7", "#F0F9FF", "#FFF1F2"]
THEME_STROKES = ["#E879F9", "#2DD4BF", "#FB923C", "#22D3EE", "#4ADE80", "#A78BFA",
                 "#F87171", "#FACC15", "#818CF8", "#A3E635", "#38BDF8", "#FB7185"]
PALETTE = ["#FFFFFF", "#D5DCE8", "#566B8F", "#000000", *TINTS, *STRONGS, *THEME_FILLS, *THEME_STROKES]
WHITE, RULE, WIRE, BLACK, TINT = range(5)
STRONG = TINT + len(TINTS)
THEME_FILL = STRONG + len(STRONGS)
THEME_STROKE = THEME_FILL + len(THEME_FILLS)
FOREGROUND = 0xFFFF       # COLR: the CSS text colour


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]


def hline(x0, x1, y, width=LINE):
    h = width // 2
    return rect(min(x0, x1) - h, y - h, max(x0, x1) + h, y + h)


def vline(x, y0, y1, width=LINE):
    h = width // 2
    return rect(x - h, min(y0, y1) - h, x + h, max(y0, y1) + h)


# Lines and their corners.
#
# A line is a chain of pieces, and every piece's glyph origin lies on its own
# centre line: a renderer that snaps origins to pixels then moves two pieces of
# one straight stretch alike. Straight pieces stop BEND short of a turn. A "knee"
# glyph, placed where the two centre lines cross, draws the arc between them.


def knee(sx, sy, radius, width):
    """The outline of a corner whose arms leave the origin towards x = sx, y = sy.
    Its horizontal arm reaches BEND, where the straight piece ends, even when the
    radius is smaller; the vertical arm ends with the arc."""
    half = width // 2

    def arc(r):
        return [(round(sx * (radius - r * math.sin(a))), round(sy * (radius - r * math.cos(a))))
                for a in (math.pi / 2 * n / 8 for n in range(9))]

    points = [*arc(radius + half), *reversed(arc(radius - half))]
    if radius < BEND:
        points += [(sx * BEND, sy * half), (sx * BEND, -sy * half)]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    return points if area < 0 else points[::-1]  # TrueType's outer direction


def bend(fea, bends, width, color, suffix=""):
    """Give pieces their corners: `bends` maps a piece to (dx, dy, sx, sy, radius)
    of each of its turns, (dx, dy) being the corner from the piece's origin.

    Run it after every lookup that picks or places a piece: it follows each with
    its knees, and places them on it. A second width needs a `suffix` of its own.
    """
    font = fea.font
    anchors = {}  # turn number -> {(dx, dy): {knee: its pieces}}
    rules = []
    for piece, turns in bends.items():
        knees = []
        for n, (dx, dy, sx, sy, radius) in enumerate(turns):
            # One family per turn number: the second turn's attach skips the first knee.
            name = f"kn_{'ab'[n]}{'lr'[sx > 0]}{'du'[sy > 0]}{radius}{suffix}"
            if name not in font.glyphs:
                font.colored(name, [([knee(sx, sy, radius, width)], color)])
            anchors.setdefault(n, {}).setdefault((dx, dy), {}).setdefault(name, []).append(piece)
            knees.append(name)
        rules.append(f" sub {piece} by {piece} {' '.join(knees)};")
    fea.lookup(rules)
    for places in anchors.values():
        marks = list(dict.fromkeys(name for at in places.values() for name in at))
        fea.attach(marks, [(list(dict.fromkeys(p for ps in at.values() for p in ps)), dx, dy)
                           for (dx, dy), at in places.items()])


class Font:
    """Glyphs drawn in design units of 1/1000 em. `scale` shrinks what is written
    to the file, and its units per em with it: the ERD fonts need the range."""

    def __init__(self, scale=1):
        self.scale = scale
        self.glyphs, self.advances, self.layers, self.cmap = {}, {}, {}, {}
        self.bases = set()
        self.polygons = {}
        self.add(".notdef", [rect(50, 0, 450, 700)], advance=500, base=True)

    def add(self, name, polygons=(), advance=0, base=False, pen=None):
        if name in self.glyphs:
            return name
        if pen is None:
            pen = TTGlyphPen(None)
            self.polygons[name] = polygons
            for points in polygons:
                pen.moveTo(self.units(points[0]))
                for point in points[1:]:
                    pen.lineTo(self.units(point))
                pen.closePath()
        self.glyphs[name] = pen.glyph()
        self.advances[name] = round(advance * self.scale)
        if base:
            self.bases.add(name)
        return name

    def units(self, point):
        # Halves round up, so that strokes of one width stay of one width.
        return tuple(math.floor(v * self.scale + 0.5) for v in point)

    def inked(self, name):
        """Make a text glyph a COLR glyph in the CSS text colour. Chrome paints
        COLR glyphs of 160-256 device px after plain ones: a plain letter would
        be buried under the fill it stands on."""
        self.layers[name] = [(name, FOREGROUND)]
        return name

    def colored(self, name, parts):
        """A visible glyph made of (polygons, palette index) COLR layers."""
        self.add(name, [p for polys, _ in parts for p in polys])
        self.layers[name] = [(self.add(f"{name}.l{n}", polys), color) for n, (polys, color) in enumerate(parts)]
        return name

    def recolored(self, name, source, colors):
        """The outlines of the colour glyph `source` in other colours, as `name`."""
        layers = [layer for layer, _ in self.layers[source]]
        self.add(name, pen=composite(self, [(layer, 0, 0) for layer in layers]))
        self.layers[name] = list(zip(layers, colors, strict=True))
        return name


def composite(font, parts):
    """A pen holding the (glyph name, dx, dy) components."""
    pen = TTGlyphPen(font.glyphs)
    for name, dx, dy in parts:
        pen.addComponent(name, (1, 0, 0, 1, *font.units((dx, dy))))
    return pen


def _line(points, dash, width):
    """(axis, box) of a horizontal or vertical stroke long enough to dash, else None."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    box = min(xs), min(ys), max(xs), max(ys)
    w, h = box[2] - box[0], box[3] - box[1]
    if len(points) != 4 or len(set(xs)) != 2 or len(set(ys)) != 2 or min(w, h) != width or max(w, h) <= 2 * dash + width:
        return None
    return int(h > w), box


def dashed(font, name, dash, period, width):
    """The colour glyph `name` with its long straight strokes dashed.

    Dashes are composites of runs of 1, 2, 4... dashes, so a long line stays small.
    """
    def run(axis, n):
        """A glyph of n (a power of two) dashes from the origin."""
        glyph = f"dash{'hv'[axis]}{n}"
        if glyph not in font.glyphs:
            if n == 1:
                h = width // 2
                font.add(glyph, [rect(-h, 0, h, dash) if axis else rect(0, -h, dash, h)])
            else:
                half = run(axis, n // 2)
                shift = n // 2 * period
                second = (half, 0, shift) if axis else (half, shift, 0)
                font.add(glyph, pen=composite(font, [(half, 0, 0), second]))
        return glyph

    layers, whole = [], []
    for layer, color in font.layers[name]:
        solid, parts = [], []
        for points in font.polygons[layer]:
            line = _line(points, dash, width)
            if line is None:
                solid.append(points)
                continue
            axis, (x0, y0, x1, y1) = line
            start, end = (y0, y1) if axis else (x0, x1)
            across = (x0 + x1) // 2 if axis else (y0 + y1) // 2
            at = lambda run_name, offset: (run_name, across, offset) if axis else (run_name, offset, across)
            # A dash at each end, so that corners stay joined: the last one may
            # overlap the one before it, and no gap is wider than the others.
            count = (end - start - dash + period - 1) // period
            offset = start
            for bit in reversed(range(count.bit_length())):
                if count >> bit & 1:
                    parts.append(at(run(axis, 1 << bit), offset))
                    offset += (1 << bit) * period
            parts.append(at(run(axis, 1), end - dash))
        for piece, args in (("s", {"polygons": solid}), ("d", {"pen": composite(font, parts)} if parts else {})):
            if args.get("polygons") or args.get("pen"):
                glyph = font.add(f"{layer}{piece}", **args)
                layers.append((glyph, color))
                whole.append((glyph, 0, 0))
    font.layers[f"{name}d"] = layers
    return font.add(f"{name}d", pen=composite(font, whole))


def text_outlines(scale=1):
    """Return `draw(pen, text, x, y, size, squeeze)`, which writes monospace text into a
    pen. `squeeze` narrows the characters without lowering them."""
    outline = TTFont(OUTLINES)
    glyphset, best = outline.getGlyphSet(), outline.getBestCmap()
    em = CHAR / outline["hmtx"][best[ord("a")]][0]

    def draw(pen, text, x, y, size=1.0, squeeze=1.0):
        for n, ch in enumerate(text):
            step = em * size * scale
            outlines = DecomposingRecordingPen(glyphset)
            glyphset[best[ord(ch)]].draw(outlines)
            at = (x + n * CHAR * size * squeeze) * scale, y * scale
            outlines.replay(TransformPen(pen, (step * squeeze, 0, 0, step, *at)))

    return draw


def one(a, b):
    """A single substitution rule."""
    return f" sub {a} by {b};"


class Features:
    def __init__(self, font):
        self.font, self.classes, self.text = font, {}, []
        self.gsub, self.dist, self.mkmk, self.count = [], [], [], 0
        self.shared = []  # single substitutions that contextual rules call, as {glyph: result}
        self.glyph_form = []  # one input glyph of each lookup to rewrite, see `glyph_form`

    def cls(self, glyphs):
        key = tuple(glyphs)
        if key not in self.classes:
            self.classes[key] = f"@c{len(self.classes)}"
        return self.classes[key]

    def sub(self, back, glyphs, results, ahead=""):
        """A rule that turns glyphs[i] into results[i] between `back` and `ahead`.

        feaLib gives every rule whose result differs a lookup of its own, too
        many for one font. These rules call shared lookups instead, each one
        used for as many of them as agree.
        """
        pairs = list(zip(glyphs, results, strict=True))
        for number, table in enumerate(self.shared):
            if all(table.get(g, r) == r for g, r in pairs):
                break
        else:
            number, table = len(self.shared), {}
            self.shared.append(table)
        table.update(pairs)
        return f" sub {back} {self.cls(glyphs) if len(glyphs) > 1 else glyphs[0]}' lookup s{number} {ahead};"

    def lookup(self, rules, see=None, into=None, first=False):
        """One lookup; `see` lists every mark the lookup is allowed to look at. Lookups
        run in the order they are written: `first` puts one before all of them."""
        name = f"l{self.count}"
        self.count += 1
        body = [f"lookup {name} useExtension {{"]
        if see is not None:
            body.append(f" lookupflag UseMarkFilteringSet {self.cls(see)};")
        body += rules
        body.append(f"}} {name};")
        at = 0 if first else len(self.text)
        self.text[at:at] = body
        (self.gsub if into is None else into).append(name)
        return name

    def attach(self, marks, anchors):
        """Mark-to-mark: each of `marks` follows the previous glyph in the set."""
        name = f"@a{self.count}"
        self.text.append(f"markClass {self.cls(marks)} <anchor 0 0> {name};")
        see = list(dict.fromkeys([g for glyphs, _, _ in anchors for g in glyphs] + marks))
        self.lookup([f" pos mark {self.cls(glyphs)} <anchor {x} {y}> mark {name};" for glyphs, x, y in anchors],
                    see=see, into=self.mkmk)

    def attach_values(self, marks, anchors, chunk=100):
        """Mark-to-mark: marks[v] follows a glyph of each (bases, point) at point(v).

        The bases are split over lookups: one table of them all would overflow.
        """
        classes = []
        for value, mark in marks.items():
            name = f"@r{self.count}_{value}"
            self.text.append(f"markClass {mark} <anchor 0 0> {name};")
            classes.append((value, name))
        see = [g for bases, _ in anchors for g in bases] + list(marks.values())
        for bases, point in anchors:
            for start in range(0, len(bases), chunk):
                at = self.cls(bases[start:start + chunk])
                self.lookup([" pos mark {} <anchor {} {}> mark {};".format(at, *point(value), name)
                             for value, name in classes], see=see, into=self.mkmk)

    def source(self):
        marks = [g for g in self.font.glyphs if g not in self.font.bases]
        bases = sorted(self.font.bases)
        head = ["languagesystem DFLT dflt;", "languagesystem latn dflt;"]
        marks_cls = self.cls(marks)
        head += [f"{name} = [{' '.join(glyphs)}];" for glyphs, name in self.classes.items()]
        for number, table in enumerate(self.shared):
            head += [f"lookup s{number} useExtension {{", *(one(g, r) for g, r in table.items()), f"}} s{number};"]
        head.append(f"table GDEF {{ GlyphClassDef [{' '.join(bases)}], , {marks_cls}, ; }} GDEF;")
        tail = []
        for tag, lookups in (("ccmp", self.gsub), ("dist", self.dist), ("mkmk", self.mkmk)):
            tail += [f"feature {tag} {{"] + [f" lookup {n};" for n in lookups] + [f"}} {tag};"]
        source = "\n".join(head + self.text + tail)
        if self.font.scale == 1:
            return source
        units = lambda m: str(round(int(m[0]) * self.font.scale))
        return re.sub(r"(?:(?<=<anchor )|(?<= <))-?\d+ -?\d+",
                      lambda m: re.sub(r"-?\d+", units, m[0]), source)


def num(v):
    """A value as part of a glyph name."""
    if isinstance(v, tuple):
        return "_".join(map(num, v))
    return f"m{-v}" if isinstance(v, int) and v < 0 else str(v)


class Registers:
    """Arithmetic over register glyphs: zero-advance marks that each stand for a
    value. Each lookup sees only the registers it names, at any distance."""

    def __init__(self, fea, add):
        self.fea, self.add = fea, add

    def family(self, name, values):
        """One glyph per value."""
        return {v: self.add(f"{name}{num(v)}") for v in values}

    def every(self, families):
        return [g for f in families for g in f.values()]

    def rule(self, back, glyph, out):
        """`glyph` (or each of a list) becomes `out` after the glyphs or lists of `back`."""
        glyphs, results = (glyph, out) if isinstance(glyph, list) else ([glyph], [out])
        return self.fea.sub(" ".join(b if isinstance(b, str) else self.fea.cls(b) for b in back), glyphs, results)

    def lookup(self, rules, see):
        self.fea.lookup(rules, see=list(dict.fromkeys(see)))

    def copy(self, sources, placeholder, out):
        """`placeholder` takes the value of the nearest source: {value: glyph or glyphs}."""
        lists = {v: g if isinstance(g, list) else [g] for v, g in sources.items()}
        self.lookup([self.rule([g], placeholder, out[v]) for v, g in lists.items()],
                    [g for gs in lists.values() for g in gs] + [placeholder])

    def combine(self, a, b, placeholder, out, f, guard=(), barrier=(), tag=None, glyph_form=False):
        """`placeholder` becomes out[f(x, y)] after glyph a[x], for the nearest value b[y].

        It first copies y, so that one rule covers every y for one x. `guard`
        holds glyphs that must come before a[x]; `barrier` holds glyphs that a key
        without that guard has in its place, so the rule cannot borrow another's.
        Placeholders that no lookup sees side by side share their copies by `tag`.
        `glyph_form` writes its rules out glyph by glyph (see `glyph_form`).
        """
        held = {y: self.add(f"{tag or placeholder}_{num(y)}") for y in b}
        self.copy(b, placeholder, held)
        firsts = {x: g if isinstance(g, list) else [g] for x, g in a.items()}
        rules = []
        for x, first in firsts.items():
            pairs = [(held[y], out[f(x, y)]) for y in b if f(x, y) in out]
            if pairs:
                inputs, results = zip(*pairs)
                rules.append(self.rule([*guard, first], list(inputs), list(results)))
        if glyph_form:
            self.fea.glyph_form.append(next(iter(held.values())))
        self.lookup(rules, [g for gs in [*guard, *firsts.values()] for g in gs] + [*held.values(), *barrier])

    def count(self, counters, placeholder, stops=()):
        """Number the placeholders: counters[0], counters[1]... from each stop on."""
        first = self.fea.lookup([one(placeholder, counters[0])], into=[])
        self.lookup([self.rule([a], placeholder, b) for a, b in zip(counters, counters[1:])] +
                    [f" sub {placeholder}' lookup {first};"], counters + [placeholder, *stops])

    def maximum(self, ordered, stops=()):
        """Carry the largest of a run of glyphs, in value order, to its first."""
        cls = self.fea.cls
        self.lookup([f" rsub {cls(ordered[:i])}' {b} by {cls([b] * i)};" for i, b in enumerate(ordered) if i],
                    ordered + list(stops))

    def announce(self, placeholder, copies, out, stops=()):
        """`placeholder` takes, from the first of the copies after it, out[value]."""
        self.lookup([self.fea.sub("", [placeholder], [out[v]], ahead=g) for v, g in copies.items()],
                    [placeholder, *copies.values(), *stops])


# The pages' favicon, as files beside them in build/; playground.py copies them there.
ICONS = """<link rel="icon" href="favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="apple-touch-icon.png">"""


def demo(font_bytes, webkit_bytes, example, ink="#14223d"):
    data = base64.b64encode(font_bytes).decode()
    webkit = base64.b64encode(webkit_bytes).decode()
    ofl = html.escape(OUTLINES.with_name("OFL.txt").read_text(encoding="utf-8"))
    return f"""<!doctype html>
<meta charset="utf-8">
<title>diagram.tff: Mermaid-compatible diagrams, drawn by a font</title>
{ICONS}
<style>
@font-face {{ font-family: Diagram; src: url(data:font/woff2;base64,{data}); }}
@supports (font: -apple-system-body) {{
@font-face {{ font-family: Diagram; src: url(data:font/woff2;base64,{webkit}); }}
}}
body {{ margin: 24px; font: 14px/1.5 system-ui, sans-serif; color: {ink}; background: #fff; }}
textarea {{ display: block; box-sizing: border-box; width: 100%; height: 640px; margin-top: 12px;
  padding: 16px; border: 1px solid #c9d3e3; border-radius: 8px; color: {ink}; overflow: auto;
  font: 120px/normal Diagram; white-space: pre; word-break: keep-all; }}
#source:checked ~ textarea {{ font: 14px/1.6 ui-monospace, monospace; white-space: pre-wrap; word-break: break-all; }}
</style>
<h1>diagram.tff</h1>
<p>Mermaid-compatible diagrams, drawn by a font. The diagram is this textarea, shaped by the font. No JavaScript.</p>
<input type="checkbox" id="source"> <label for="source">Show and edit the source</label>
<textarea spellcheck="false">{html.escape(example)}</textarea>
<details>
<summary>Font license: SIL Open Font License 1.1</summary>
<p>The font in this page is a modified version of JetBrains Mono. It is under the OFL only; the MIT License of the diagram.tff source code, Copyright (c) 2026 8bu.dev, does not cover it. JetBrains Mono is a trademark of JetBrains s.r.o.</p>
<pre>{ofl}</pre>
</details>
<p><small>By <a href="https://8bu.dev">8bu.dev</a></small></p>
"""


def color_table(layers, glyph_map):
    """A COLR table that draws each colour glyph twice over: as version 1 paint
    graphs and as version 0 layers.

    Firefox rasterizes a version 0 glyph on a surface as large as the bounding box
    of the whole font, and keeps it. These boxes are tens of em wide and tall, so
    a screenshot or a tab preview took gigabytes. A paint graph gets a surface of
    the glyph's own size. WebKit fills each glyph of this table solid (WebKit bug
    337117): it alone gets a copy of the font with only the layers.
    """
    def paint(glyph, color):
        solid = {"Format": PaintFormat.PaintSolid, "PaletteIndex": color, "Alpha": 1}
        return {"Format": PaintFormat.PaintGlyph, "Glyph": glyph, "Paint": solid}

    graphs = {name: paint(*parts[0]) if len(parts) == 1 else
              {"Format": PaintFormat.PaintColrLayers, "Layers": [paint(*part) for part in parts]}
              for name, parts in layers.items()}
    colr = buildCOLR(graphs, version=1, glyphMap=glyph_map)
    populateCOLRv0(colr.table, layers, glyph_map)
    return colr


def glyph_form(gsub, glyph):
    """Rewrite the class-based rules that take `glyph` as input into glyph-based
    ones (chaining context format 2 to 1, one glyph of back context each).

    Chromium's shaper misses some class-based rules that other HarfBuzz builds
    match; fontTools picks that form by size and has no switch against it. The
    rule sets of glyphs that agree are stored once, so the font stays small.
    """
    found = [ext for lookup in gsub.LookupList.Lookup for ext in lookup.SubTable
             if getattr(ext.ExtSubTable, "Format", None) == 2 and hasattr(ext.ExtSubTable, "BacktrackClassDef")
             and glyph in ext.ExtSubTable.Coverage.glyphs]
    assert len(found) == 1, f"one class-based lookup should take {glyph}, not {len(found)}"
    old = found[0].ExtSubTable
    back = {}
    for name, number in old.BacktrackClassDef.classDefs.items():
        back.setdefault(number, []).append(name)
    new = otTables.ChainContextSubst()
    new.Format, new.Coverage, new.ChainSubRuleSet = 1, old.Coverage, []
    for name in old.Coverage.glyphs:
        rules = []
        for rule in old.ChainSubClassSet[old.InputClassDef.classDefs.get(name, 0)].ChainSubClassRule:
            assert (len(rule.Backtrack), rule.Input, rule.LookAhead) == (1, [], [])
            for previous in back[rule.Backtrack[0]]:
                plain = otTables.ChainSubRule()
                plain.Backtrack, plain.Input, plain.LookAhead = [previous], [], []
                plain.BacktrackGlyphCount, plain.InputGlyphCount, plain.LookAheadGlyphCount = 1, 1, 0
                plain.SubstLookupRecord, plain.SubstCount = rule.SubstLookupRecord, rule.SubstCount
                rules.append(plain)
        rule_set = otTables.ChainSubRuleSet()
        rule_set.ChainSubRule, rule_set.ChainSubRuleCount = rules, len(rules)
        new.ChainSubRuleSet.append(rule_set)
    new.ChainSubRuleSetCount = len(new.ChainSubRuleSet)
    found[0].ExtSubTable = new


def compile_font(font, fea, path, *, family, ascent, example, demo_path, ink="#14223d", palette=PALETTE):
    """Write `path` (.ttf) with its .fea and .woff2, the -webkit.woff2 that WebKit
    loads instead (see `color_table`), and the demo page showing `example`."""
    start = time.monotonic()
    # WebKit's canvas resets the advance of whatever glyph U+0020 maps to, and after shaping that advance holds
    # where the next glyph goes. So U+0020 is a stub that the first lookup turns into the space the rules know.
    # `dsl.js` writes U+00A0 instead, which WebKit neither resets nor breaks a line at.
    space, stub = font.cmap[ord(" ")], font.add("stub")
    fea.lookup([one(stub, space)], first=True)
    # Chromium shapes word by word unless the glyph of U+0020 takes part in positioning.
    fea.lookup([f" pos {stub} <1 0 0 0>;"], into=fea.dist)
    cmap = {**font.cmap, ord(" "): stub, 0xA0: space}
    source = fea.source()
    path.parent.mkdir(exist_ok=True)
    path.with_suffix(".fea").write_text(source)

    fb = FontBuilder(round(1000 * font.scale), isTTF=True)
    ascent, descent = round(ascent * font.scale), round((LINE_HEIGHT - ascent) * font.scale)
    fb.setupGlyphOrder(list(font.glyphs))
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(font.glyphs)
    glyf = fb.font["glyf"]
    fb.setupHorizontalMetrics(
        {name: (width, getattr(glyf[name], "xMin", 0)) for name, width in font.advances.items()})
    fb.setupHorizontalHeader(ascent=ascent, descent=-descent)
    # The outlines are JetBrains Mono's: its notices and the OFL stay with the font.
    upstream = TTFont(OUTLINES)["name"]
    fb.setupNameTable({
        "familyName": family, "styleName": "Regular",
        "copyright": upstream.getDebugName(0), "trademark": upstream.getDebugName(7),
        "description": "Modified version of JetBrains Mono, made for diagram.tff by 8bu.dev.",
        "designer": "8bu.dev", "designerURL": "https://8bu.dev",
        "licenseDescription": upstream.getDebugName(13), "licenseInfoURL": upstream.getDebugName(14),
    })
    fb.setupOS2(fsType=0, sTypoAscender=ascent, sTypoDescender=-descent,
                usWinAscent=ascent, usWinDescent=descent)
    fb.setupPost(keepGlyphNames=True)
    fb.font["CPAL"] = buildCPAL([[tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) + (1.0,)
                                  for c in palette]])
    fb.font["COLR"] = color_table(font.layers, fb.font.getReverseGlyphMap())
    print(f"{path.stem}: {len(font.glyphs)} glyphs, {fea.count} lookups; compiling", flush=True)
    addOpenTypeFeaturesFromString(fb.font, source)
    for glyph in fea.glyph_form:
        glyph_form(fb.font["GSUB"].table, glyph)
    fb.save(path)
    web = TTFont(path)
    web.flavor = "woff2"
    web.save(path.with_suffix(".woff2"))
    web["COLR"] = buildCOLR(font.layers, version=0, glyphMap=web.getReverseGlyphMap())
    webkit = path.with_name(f"{path.stem}-webkit.woff2")
    web.save(webkit)
    demo_path.write_text(demo(path.with_suffix(".woff2").read_bytes(), webkit.read_bytes(), example, ink))
    print(f"{path.stem}: ttf {path.stat().st_size:,} B, woff2 {path.with_suffix('.woff2').stat().st_size:,} B, "
          f"{time.monotonic() - start:.1f}s")
