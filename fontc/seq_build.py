"""Compile the sequence diagram font: GSUB reads the statements, GPOS places the rows.

    uv run -m fontc.build   # also writes build/sequenceDiagram.ttf, .woff2 and its demo page

Every glyph is a zero-advance mark. An outline holds its own x, since a column
fixes it; a row's glyphs hang from the row's counter glyph, which GPOS drops to
the row's height. The participants follow the rows, so their count runs back to
every row, which then draws that many lifelines. Glyph order in the shaped run:

    R life... frame1 frame2 content...  per row, then per participant
    P Y boxtop boxbottom Ttop Tbottom ts ts c c' c c'...
"""
from fontTools.pens.ttGlyphPen import TTGlyphPen

from . import seq_geometry as G
from .jsdsl import text_of
from .core import (BLACK, CHAR, LINE, OUT, PALETTE, ROOT, WHITE, Features, Font, compile_font, composite, dashed,
                  hline, knee, rect, text_outlines, vline)
from .seq_schema import (ARROWS, KINDS, LETTERS, MAX_DEPTH, MAX_MESSAGE, MAX_PARTICIPANTS, MAX_ROWS, MAX_TITLE,
                        SIDES, TEXT_CHARS)

FONT = OUT / "sequenceDiagram.ttf"
FAMILY = "sequenceDiagram"
INK = "#333333"           # text colour of the theme
# Mermaid's default theme.
COLOURS = ["#ECECFF", "#DACEF3", "#FFF5AD", "#AAAA33", "#333333"]
ACTOR_FILL, ACTOR_BORDER, NOTE_FILL, NOTE_BORDER, SIGNAL = range(len(PALETTE), len(PALETTE) + len(COLOURS))

RADIUS = 32               # corners of the loop of a message to itself


def move(points, dx, dy):
    return [(x + dx, y + dy) for x, y in points]


def disc(x, y, r):
    """A circle of 16 sides, clockwise."""
    unit = [(0, 1), (0.38, 0.92), (0.71, 0.71), (0.92, 0.38), (1, 0), (0.92, -0.38), (0.71, -0.71), (0.38, -0.92),
            (0, -1), (-0.38, -0.92), (-0.71, -0.71), (-0.92, -0.38), (-1, 0), (-0.92, 0.38), (-0.71, 0.71),
            (-0.38, 0.92)]
    return [(round(x + r * u), round(y + r * v)) for u, v in unit]


def stroke(x0, y0, x1, y1, width=LINE):
    """A straight stroke at any angle, clockwise."""
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    nx, ny = (y0 - y1) * width / 2 / length, (x1 - x0) * width / 2 / length
    return [(round(x + u), round(y + v)) for x, y, u, v in
            ((x0, y0, nx, ny), (x1, y1, nx, ny), (x1, y1, -nx, -ny), (x0, y0, -nx, -ny))]


def frame(x0, x1, top, bottom):
    """The outline of a box, as strokes."""
    return [hline(x0, x1, top), hline(x0, x1, bottom), vline(x0, bottom, top), vline(x1, bottom, top)]


def arrow(font, name, a, b, style):
    """The line of a message from column a to column b, at the row's origin."""
    dashes, head = style.startswith("--"), style.lstrip("-")
    y = G.LINE_Y
    start, end = G.column_x(a), G.column_x(b)
    towards = 1
    lines, solid = [], []
    if a != b:
        towards = 1 if b > a else -1
        stop = end - towards * {">": 0, ">>": G.HEAD_LONG - 10, "x": G.CROSS_AT}[head]
        lines.append(hline(start, stop, y))
    else:
        towards = -1
        out, low = start + G.LOOP_OUT, y - G.LOOP_DOWN
        stop = start + {">": 0, ">>": G.HEAD_LONG - 10, "x": G.CROSS_AT}[head]
        lines += [rect(start, y - LINE // 2, out - RADIUS, y + LINE // 2),
                  rect(stop, low - LINE // 2, out - RADIUS, low + LINE // 2),
                  vline(out, low + RADIUS, y - RADIUS)]
        solid += [move(knee(-1, -1, RADIUS, LINE), out, y), move(knee(-1, 1, RADIUS, LINE), out, low)]
        y = low
    if head == ">>":
        back = end - towards * G.HEAD_LONG
        points = [(back, y - G.HEAD_HALF), (back, y + G.HEAD_HALF), (end, y)]
        solid.append(points if towards > 0 else points[::-1])
    elif head == "x":
        x = end - towards * G.CROSS_AT
        solid += [stroke(x - G.CROSS, y - G.CROSS, x + G.CROSS, y + G.CROSS),
                  stroke(x - G.CROSS, y + G.CROSS, x + G.CROSS, y - G.CROSS)]
    font.colored(name, [(lines + solid, SIGNAL)])
    return dashed(font, name, G.DASH, G.PERIOD, LINE) if dashes else name


def glyphs_and_rules():
    font = Font()
    add = font.add
    P = range(MAX_PARTICIPANTS)
    ROWS = range(MAX_ROWS)
    DEPTHS = range(1, MAX_DEPTH + 1)
    draw = text_outlines()

    def text_pen(text, x, y, size=1.0):
        pen = TTGlyphPen(None)
        draw(pen, text, x, y, size)
        return pen

    def layered(name, parts):
        """A colour glyph of layers that are polygons or pens."""
        layers = [(add(f"{name}.l{n}", pen=part) if isinstance(part, TTGlyphPen) else add(f"{name}.l{n}", part),
                   colour) for n, (part, colour) in enumerate(parts)]
        add(name, pen=composite(font, [(layer, 0, 0) for layer, _ in layers]))
        font.layers[name] = layers
        return name

    # ---- input characters -------------------------------------------------
    def char(c):
        return f"ch{ord(c)}"

    printable = dict.fromkeys(TEXT_CHARS + "#")
    for ch in printable:
        font.cmap[ord(ch)] = font.inked(add(char(ch), pen=text_pen(ch, 0, 0)))
    font.cmap[ord(";")] = add("semi")
    chars = [char(c) for c in TEXT_CHARS]
    below = {c: font.inked(add(f"b{ord(c)}", pen=text_pen(c, 0, 0))) for c in TEXT_CHARS}  # names, bottom copy

    # ---- columns, rows ----------------------------------------------------
    life = [font.colored(f"life{c}", [([vline(G.column_x(c), -G.ROW, 0)], ACTOR_BORDER)]) for c in P]
    R = [add(f"R{k}") for k in ROWS]
    Y = [add(f"Y{k}") for k in range(MAX_ROWS + 1)]
    index = [add(f"P{c}") for c in P]
    number = []
    for n in range(1, MAX_ROWS + 1):
        text = str(n)
        left = -len(text) * CHAR * G.NUMBER_SIZE / 2
        number.append(layered(f"num{n}", [([disc(0, 0, G.NUMBER_RADIUS)], SIGNAL),
                                          (text_pen(text, left, -26, G.NUMBER_SIZE), WHITE)]))
    rq, pq, yq, mq, cnt, stopq, hsh = (add(n) for n in ("rq", "pq", "yq", "mq", "cnt", "stopq", "hash"))
    N = [add(f"N{c}") for c in P]
    stop = [add(f"stop{c}", advance=G.advance(c + 1), base=True) for c in P]

    # ---- text anchors -----------------------------------------------------
    HALVES = range(-1, 2 * MAX_PARTICIPANTS)
    baselines = {"m": G.LABEL_Y, "n": G.NOTE_Y, "f": G.TITLE_Y, "d": G.DIVIDER_Y}
    T = {(w, h): add(f"T{w}{h + 1}") for w in baselines for h in HALVES}
    left_text = [add(f"Tl{c}") for c in P]
    from_ = [add(f"from{c}") for c in P]
    longest = max(MAX_MESSAGE, MAX_TITLE)
    ts = add("ts")
    ts_b = add("tsb")
    ts_n = {n: add(f"ts{n}") for n in range(1, longest + 1)}
    tsb_n = {n: add(f"tsb{n}") for n in range(1, longest + 1)}

    # ---- participants: boxes and stick figures ----------------------------
    def participant_box(c, actor, lower):
        x = G.column_x(c)
        if actor:
            dy = G.ACTOR_SHIFT if lower else 0
            figure = [stroke(x, -108 + dy, x, -180 + dy), stroke(x - 60, -130 + dy, x + 60, -130 + dy),
                      stroke(x, -180 + dy, x - 46, -225 + dy), stroke(x, -180 + dy, x + 46, -225 + dy)]
            tail = vline(x, -30, 0) if lower else vline(x, -G.HEAD, -G.HEAD + 30)
            return [([tail], ACTOR_BORDER), ([disc(x, -70 + dy, 40)], ACTOR_BORDER), ([disc(x, -70 + dy, 30)], ACTOR_FILL),
                    (figure, ACTOR_BORDER)]
        dy = G.BOTTOM_SHIFT if lower else 0
        top, bottom = G.BOX[0] + dy, G.BOX[1] + dy
        x0, x1 = x - G.BOX_HALF, x + G.BOX_HALF
        tail = vline(x, top, 0) if lower else vline(x, -G.HEAD, bottom)
        return [([tail], ACTOR_BORDER), ([rect(x0, bottom, x1, top)], ACTOR_FILL),
                (frame(x0, x1, top, bottom), ACTOR_BORDER)]

    declared = {"p": add("dp"), "a": add("da")}
    numbered_decl = {(k, c): add(f"d{k}{c}") for k in declared for c in P}
    boxes, names, lower_names = {}, {}, {}
    for k in declared:
        for c in P:
            boxes[k, c] = [layered(f"box{k}{c}{w}", participant_box(c, k == "a", w == "l")) for w in "ul"]
            names[k, c] = add(f"Tn{k}{c}")
            lower_names[k, c] = add(f"Tm{k}{c}")

    # ---- messages ---------------------------------------------------------
    heads = {m: add(f"head{ord(m)}") for m in LETTERS + "^<>{}|=@."}
    src = [heads[c] for c in LETTERS]
    ar = [add(f"ar{t}") for t in range(len(ARROWS))]
    z, zc, zz = add("z"), add("zc"), add("zz")
    to = [add(f"to{c}") for c in P]
    message = {(a, b, t): add(f"m{a}{b}_{t}") for a in P for b in P for t in range(len(ARROWS))}
    line = {(a, b, t): arrow(font, f"msg{a}{b}_{t}", a, b, ARROWS[t]) for a, b, t in message}

    # ---- notes ------------------------------------------------------------
    notes = {("over", a, b): add(f"nover{a}{b}") for a in P for b in P if a <= b}
    notes |= {(side, a, a): add(f"n{side}{a}") for side in ("left", "right") for a in P}
    zn = add("zn")
    tiles = {}  # note -> its pieces
    for key in notes:
        x0, x1 = G.note_span(*key)
        tiles[key] = []
        for x, width, first, last in G.note_tiles(x0, x1):
            name = f"note{x}_{width}_{int(first)}{int(last)}"
            if name not in font.glyphs:
                top, bottom = G.NOTE
                border = [hline(x, x + width, top), hline(x, x + width, bottom)]
                border += [vline(x, bottom, top)] * first + [vline(x + width, bottom, top)] * last
                font.colored(name, [([rect(x, bottom, x + width, top)], NOTE_FILL), (border, NOTE_BORDER)])
            tiles[key].append(name)

    # ---- frames -----------------------------------------------------------
    spans = [(wl, lo, hi, wr) for lo in P for hi in P if lo <= hi for wl in (0, 1) for wr in (0, 1)]
    span_name = lambda s: "".join(map(str, s))
    states = {}  # (state, depth, span) -> glyph
    for d in DEPTHS:
        for s in spans:
            x0, x1 = G.frame_edges(d, *s)
            for state in "oise":
                top = G.FRAME_TOP if state == "o" else 0
                bottom = G.FRAME_END if state == "e" else -G.ROW
                lines = [vline(x0, bottom, top), vline(x1, bottom, top)]
                if state == "o":
                    lines.append(hline(x0, x1, G.FRAME_TOP))
                elif state == "s":
                    lines.append(hline(x0, x1, G.FRAME_TOP))
                elif state == "e":
                    lines.append(hline(x0, x1, G.FRAME_END))
                name = f"f{state}{d}_{span_name(s)}"
                font.colored(name, [(lines, ACTOR_BORDER)])
                states[state, d, s] = dashed(font, name, G.DASH, G.PERIOD, LINE)
    q = {(w, d): add(f"q{w}{d}") for w in ("", "o", "s", "e") for d in DEPTHS}
    openers = {(d, kind): add(f"ok{d}_{kind}") for d in DEPTHS for kind in KINDS}
    kinds = {(d, kind): add(f"kind{d}_{kind}") for d in DEPTHS for kind in KINDS}
    zk, zl, zs = add("zk"), add("zl"), add("zs")
    span = {s: add(f"sp{span_name(s)}") for s in spans}
    tab = {}
    for d, kind in kinds:
        for wl in (0, 1):
            for lo in P:
                x0 = G.frame_edges(d, wl, lo, lo, 0)[0]
                top, low = G.FRAME_TOP, G.FRAME_TOP - G.TAB_HEIGHT
                shape = [(x0, low), (x0, top), (x0 + G.TAB_WIDTH, top), (x0 + G.TAB_WIDTH, low + G.TAB_CUT),
                         (x0 + G.TAB_WIDTH - G.TAB_CUT, low)]
                edge = [stroke(*a, *b) for a, b in zip(shape, shape[1:] + shape[:1])]
                left = x0 + (G.TAB_WIDTH - len(kind) * CHAR) / 2
                tab[d, kind, wl, lo] = layered(f"tab{d}_{kind}_{wl}{lo}", [
                    ([shape], ACTOR_FILL), (edge, ACTOR_BORDER), (text_pen(kind, left, G.TAB_Y), BLACK)])
    divide_q = {d: add(f"Tq{d}") for d in DEPTHS}  # one a depth: the other's lookup must not take it

    fea = Features(font)
    cls = fea.cls

    # ---- statements -------------------------------------------------------
    inside = cls(chars + [char("#")] + list(heads.values()))
    for mark, head in heads.items():
        fea.lookup([f" ignore sub {inside} {char(mark)}';", f" sub {char(mark)}' by {head};"])
    fea.lookup([f" ignore sub {inside} {char('#')}';", f" sub {char('#')}' by {hsh};"])

    # Messages: the arrow, then the target, then the colon.
    ordered = sorted(range(len(ARROWS)), key=lambda t: -len(ARROWS[t]))
    sources = cls(src)
    fea.lookup([fea.sub(sources, [char("-")], [ar[t]], " ".join(char(c) for c in ARROWS[t][1:])) for t in ordered])
    after = cls(ar + [z])
    letters = [char(c) for c in LETTERS]
    fea.lookup([f" sub {after} {cls([char(c) for c in '->x'])}' by {z};"]
               + [f" sub {after} {letter}' by {to[c]};" for c, letter in enumerate(letters)]
               + [f" sub {cls(to)} {char(':')}' by {zc};"])
    fea.lookup([fea.sub("", [src[a]], [message[a, b, t]], " ".join([ar[t], *[z] * (len(ARROWS[t]) - 1), to[b]]))
                for a, b, t in message])

    # Notes.
    note_rules = []
    for (side, a, b), name in notes.items():
        mark = heads[SIDES[side]]
        ahead = [letters[a], *([letters[b]] if b != a else []), char(":")]
        note_rules.append(((side, a, b), fea.sub("", [mark], [name], " ".join(ahead))))
    note_rules.sort(key=lambda rule: rule[0][1] == rule[0][2])  # two letters before one
    fea.lookup([rule for _, rule in note_rules])
    noted = cls(list(notes.values()) + [zn])
    fea.lookup([f" sub {noted} {cls(letters)}' by {zn};", f" sub {noted} {char(':')}' by {zc};"])

    # Frames: the depth is the number of braces.
    for mark in "{}|":
        head = heads[mark]
        heads[mark, 2] = add(f"head{ord(mark)}_2")
        fea.lookup([fea.sub("", [head], [zz], char(mark)), f" sub {zz} {char(mark)}' by {heads[mark, 2]};"])
    frame_head = {(mark, d): heads[mark] if d == 1 else heads[mark, 2] for mark in "{}|" for d in DEPTHS}
    fea.lookup([fea.sub("", [frame_head["{", d]], [openers[d, kind]], " ".join(char(c) for c in kind + " "))
                for d, kind in openers])
    kind_letters = [char(c) for c in dict.fromkeys("".join(KINDS) + " ")]
    fea.lookup([f" sub {cls(list(openers.values()) + [zk])} {cls(kind_letters)}' by {zk};"])
    fea.lookup([f" sub {zk} {char('<')}' by {zl};"])
    rules = []
    for wl, lo, hi, wr in spans:
        ahead = f"{letters[hi]} {char('>') if wr else char(':')}"
        rules.append(fea.sub(zl if wl else zk, [letters[lo]], [span[wl, lo, hi, wr]], ahead))
    fea.lookup(rules)
    spanned = cls(list(span.values()) + [zs])
    fea.lookup([f" sub {spanned} {cls(letters + [char('>')])}' by {zs};", f" sub {spanned} {char(':')}' by {zc};"])
    fea.lookup([f" sub {cls([frame_head['|', d] for d in DEPTHS])} {char(':')}' by {zc};"])

    # ---- one statement, one row -------------------------------------------
    row = lambda d=None, w=None: [rq, cnt, *(q[w if e == d else "", e] for e in DEPTHS)]
    rules = []
    for (a, b, t), name in message.items():
        text = [left_text[a]] if a == b else [T["m", a + b], ts]
        rules.append(f" sub {name} by {' '.join(row() + [line[a, b, t], from_[a], mq] + text)};")
    for (side, a, b), name in notes.items():
        out = row() + tiles[side, a, b] + [T["n", G.note_half(side, a, b)], ts]
        rules.append(f" sub {name} by {' '.join(out)};")
    for (d, kind), name in openers.items():
        rules.append(f" sub {name} by {' '.join(row(d, 'o') + [kinds[d, kind]])};")
    for d in DEPTHS:
        rules.append(f" sub {frame_head['|', d]} by {' '.join(row(d, 's') + [divide_q[d], ts])};")
        rules.append(f" sub {frame_head['}', d]} by {' '.join(row(d, 'e'))};")
    rules.append(f" sub {heads['=']} by {pq} {yq} {declared['p']};")
    rules.append(f" sub {heads['@']} by {pq} {yq} {declared['a']};")
    rules.append(f" sub {heads['.']} by {stopq};")
    fea.lookup(rules)

    # ---- names are written twice ------------------------------------------
    twice = fea.lookup([f" sub {char(c)} by {char(c)} {below[c]};" for c in TEXT_CHARS], into=[])
    bottom = list(below.values())
    fea.lookup([f" sub {cls(list(declared.values()) + bottom)} {cls(chars)}' lookup {twice};"])

    # ---- counting ---------------------------------------------------------
    def count(placeholder, counted):
        first = fea.lookup([f" sub {placeholder} by {counted[0]};"], into=[])
        fea.lookup([f" sub {a} {placeholder}' by {b};" for a, b in zip(counted, counted[1:])]
                   + [f" sub {placeholder}' lookup {first};"], see=counted + [placeholder])

    count(rq, R)
    fea.lookup([f" sub {hsh} {mq}' by {number[0]};"]
               + [f" sub {a} {mq}' by {b};" for a, b in zip(number, number[1:])], see=[hsh, mq] + number)
    count(pq, index)
    none = fea.lookup([f" sub {yq} by {Y[0]};"], into=[])
    fea.lookup([f" sub {R[k]} {yq}' by {Y[k + 1]};" for k in ROWS] + [f" sub {y} {yq}' by {y};" for y in Y]
               + [f" sub {yq}' lookup {none};"], see=R + Y + [yq])
    for k in declared:
        fea.lookup([f" sub {index[c]} {declared[k]}' by {numbered_decl[k, c]};" for c in P],
                   see=index + list(declared.values()))
    fea.lookup([f" sub {index[c]} {stopq}' by {stop[c]};" for c in P], see=index + [stopq])
    fea.lookup([f" rsub {cnt}' {cls([stop[c], N[c]])} by {N[c]};" for c in P], see=[cnt] + N + stop)
    fea.lookup([f" sub {N[c]} by {' '.join(life[:c + 1])};" for c in P])
    fea.lookup([f" sub {numbered_decl[k, c]} by {' '.join(boxes[k, c])} {names[k, c]} {lower_names[k, c]} {ts} {ts_b};"
                for k, c in numbered_decl])

    # ---- frames: each row learns the frames around it ---------------------
    all_kinds = cls(list(kinds.values()))
    for d in DEPTHS:
        fea.lookup([fea.sub("", [q["o", d]], [states["o", d, s]], f"{all_kinds} {span[s]}") for s in spans],
                   see=[q["o", d]] + list(kinds.values()) + list(span.values()))
    for d in DEPTHS:
        rules, mine = [], [q[w, d] for w in ("", "s", "e")]
        for s in spans:
            back = cls([states[state, d, s] for state in "ois"])
            rules.append(fea.sub(back, mine, [states[state, d, s] for state in "ise"]))
        fea.lookup(rules, see=mine + [g for (state, e, s), g in states.items() if e == d])
    for d in DEPTHS:
        own = [kinds[d, kind] for kind in KINDS]
        rules = [fea.sub(states["o", d, s], own, [tab[d, kind, s[0], s[1]] for kind in KINDS]) for s in spans]
        fea.lookup(rules, see=own + [states["o", d, s] for s in spans])
        fea.lookup([fea.sub(states["s", d, s], [divide_q[d]], [T["d", s[1] + s[2]]]) for s in spans],
                   see=[divide_q[d]] + [states["s", d, s] for s in spans])

    fea.lookup([f" sub {name} by {T['f', s[1] + s[2]]} {ts};" for s, name in span.items()])

    # ---- text lengths, to centre it ---------------------------------------
    for start, lengths, letters_ in ((ts, ts_n, chars), (ts_b, tsb_n, bottom)):
        any_ = cls(letters_)
        fea.lookup([f" sub {start}' {' '.join([any_] * n)} semi by {lengths[n]};" for n in sorted(lengths, reverse=True)],
                   see=[start, "semi"] + letters_)

    # ---- positioning ------------------------------------------------------
    pos = [f" pos {g} <0 {G.row_y(k)} 0 0>;" for k, g in enumerate(R)]
    pos += [f" pos {g} <0 {G.row_y(k)} 0 0>;" for k, g in enumerate(Y)]
    for (k, c), g in names.items():
        y = G.ACTOR_NAME_Y if k == "a" else G.NAME_Y
        pos.append(f" pos {g} <{G.column_x(c)} {y} 0 0>;")
    fea.lookup(pos, into=fea.dist)

    flat = (life + list(dict.fromkeys(states.values())) + list(tab.values()) + list(dict.fromkeys(line.values()))
            + list(dict.fromkeys(g for pieces in tiles.values() for g in pieces)))
    fea.attach(flat, [(R + flat, 0, 0)])
    at_row = R + flat
    for (w, h), g in T.items():
        fea.attach([g], [(at_row, G.middle_x(h), baselines[w])])
    for c in P:
        fea.attach([left_text[c]], [(at_row, G.column_x(c) + G.LOOP_TEXT, G.LABEL_Y)])
        fea.attach([from_[c]], [(at_row, G.column_x(c), G.LINE_Y)])
    fea.attach(number, [(from_, 0, 0)])
    for k in declared:
        for c in P:
            upper, lower = boxes[k, c]
            fea.attach([lower], [(Y, 0, 0)])
            shift = (G.ACTOR_NAME_Y if k == "a" else G.NAME_Y) + (G.ACTOR_SHIFT if k == "a" else G.BOTTOM_SHIFT)
            fea.attach([lower_names[k, c]], [([lower], G.column_x(c), shift)])
    for n, g in ts_n.items():
        fea.attach([g], [(list(T.values()) + list(names.values()), -n * CHAR // 2, 0)])
    for n, g in tsb_n.items():
        fea.attach([g], [(list(lower_names.values()), -n * CHAR // 2, 0)])
    fea.attach(chars, [(list(ts_n.values()) + left_text, 0, 0), (chars, CHAR, 0)])
    fea.attach(bottom, [(list(tsb_n.values()), 0, 0), (bottom, CHAR, 0)])
    return font, fea


def build():
    font, fea = glyphs_and_rules()
    example = text_of((ROOT / "examples" / "login-sequence.mmd").read_text(encoding="utf-8"))
    compile_font(font, fea, FONT, family=FAMILY, ascent=G.ASCENT, example=example,
                 demo_path=OUT / "sequenceDiagram.html", ink=INK, palette=PALETTE + COLOURS)


if __name__ == "__main__":
    build()
