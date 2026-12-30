"""Compile the ERD fonts: GSUB computes the layout, GPOS places it.

    uv run -m fontc.build   # build/{erDiagram,erDiagram-lr,classDiagram}.ttf, .woff2, demo pages and the playground

`erDiagram` lays ERDs out top to bottom (`erd_tb`), `erDiagram-lr` left to right
(`erd_lr`). Both read the same string and draw it like Mermaid's default theme.
`classDiagram` is the top-to-bottom layout with the notation of class diagrams
(`notation.py`): boxes of one column, UML markers and multiplicities.

Every glyph that depends on the table width is made for a narrow diagram, with a
twin for a wide one; a lookup swaps them in when the font finds that the diagram
is wide. Relationship marks after `>A1` become flags; a last lookup swaps a
dashed key's line glyphs for their dashed twins.

Register glyphs are zero-advance marks. Each lookup uses a mark filtering set,
so its context only sees the registers it needs, at any distance. Glyph order in
the shaped run for one table:

    R top export origin header name... row1 cells...

A relationship without a field is a cell of its own. Top to bottom, where lines
meet a table's edges, it takes no row. Left to right, the first of a table
arrives at its header and each further one at a row without columns, which
makes the box taller.

A cell that refers to its own table is a row without columns that holds the
label, with a loop beside it: right of the box top to bottom, left of it left to
right, where no line runs past a row.
"""
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

from fontTools.pens.ttGlyphPen import TTGlyphPen

from . import erd_lr
from . import erd_tb
from . import flow_build
from . import flow_geometry
from . import seq_build
from web.playground import write_playground
from . import geometry as G
from .jsdsl import text_of
from .notation import CENTRE, CHILD_MULTIPLICITY, CLASS, ERD, PARENT_MULTIPLICITY
from .core import (BEND, BLACK, CHAR, FOREGROUND, OUT, ROOT, STRONG, THEME_FILL, THEME_STROKE, TINT, WHITE,
                  Features, Font, bend, compile_font, dashed, hline, knee, one, rect, text_outlines, vline)
from .schema import (CLASS_MARKS, CLASSES, COLORS, INK, LETTERS, MAX_FIELDS, MAX_REFS, MAX_TABLE_NAME, MAX_TABLES,
                    PAD_CHAR, THEME, escape)

FONT = OUT / "erDiagram.ttf"
FONT_LR = OUT / "erDiagram-lr.ttf"
FONT_CLASS = OUT / "classDiagram.ttf"


def paint(c):
    """(fill, border) palette entries of colour c: the classes, then the theme."""
    return (TINT + c, STRONG + c) if c < CLASSES else (THEME_FILL + c - CLASSES, THEME_STROKE + c - CLASSES)


def glyphs_and_rules(lay, note):
    """The font and features of one layout module in one notation."""
    font = Font(G.SCALE)
    add = font.add
    E = range(MAX_TABLES)
    ROWS = range(1, MAX_FIELDS + 1)
    HEIGHTS = range(MAX_FIELDS + 1)   # rows of a table; also the rows a key may target
    K = range(MAX_REFS)
    C = range(COLORS)
    RANKS = range(G.RANKS)
    W = range(len(G.WIDTHS))
    suffix = ("", "w")  # of glyph names, by width

    # ---- input characters -------------------------------------------------
    draw = text_outlines(G.SCALE)

    chars = []
    for ch in note.text_chars:
        name = f"ch{ord(ch)}"
        pen = TTGlyphPen(None)
        draw(pen, ch, 0, -115)
        font.cmap[ord(escape(ch))] = font.inked(add(name, pen=pen))
        chars.append(name)
    # Condensed forms of the characters, for long field names and types.
    narrow = {}  # advance -> its glyphs, in the order of `chars`
    for width in [w for w in (*note.name_widths.values(), *note.type_widths.values()) if w != G.CHAR]:
        narrow[width] = []
        for ch in note.text_chars:
            name = f"c{width}_{ord(ch)}"
            pen = TTGlyphPen(None)
            draw(pen, ch, 0, -115, squeeze=width / G.CHAR)
            narrow[width].append(font.inked(add(name, pen=pen)))
    condensed = [g for glyphs in narrow.values() for g in glyphs]
    syntax = {ch: f"syn{ord(ch)}" for ch in "[]|*:>;"}
    for ch, name in syntax.items():
        font.cmap[ord(ch)] = add(name)
    font.cmap[ord(PAD_CHAR)] = add("pad")  # after `;`: see `schema.PAD`
    cmt = add("cmt")  # `"`: a comment follows
    font.cmap[ord('"')] = cmt
    comments = []
    for ch in note.text_chars:
        name = f"mc{ord(ch)}"
        pen = TTGlyphPen(None)
        draw(pen, ch, 0, G.COMMENT_BASELINE, G.COMMENT_CHAR / G.CHAR)
        comments.append(font.inked(add(name, pen=pen)))
    # `A[` takes a theme colour, `AC[` a class colour, `Ac[` a theme colour.
    marks_of = CLASS_MARKS + THEME

    # Relationship marks: flags after a foreign key, read by lookahead.
    fp, fd, lbl = add("fp"), add("fd"), add("lbl")
    fc = {card: add(f"fc{n}") for n, card in enumerate(note.cards) if note.cards[card]}
    parents = {form: fp if form == "o|" else add(f"fp{n}")
               for n, form in enumerate(note.parents) if note.parents[form]}
    for mark, name in {"~": fd, "=": lbl, **{note.parents[form]: g for form, g in parents.items()},
                       **{note.cards[card]: g for card, g in fc.items()}}.items():
        font.cmap[ord(mark)] = name

    # Label characters: smaller, on a white ground that interrupts their own line.
    labels = []
    for ch in note.text_chars:
        name = f"lb{ord(ch)}"
        ground = rect(-2, -46, G.LABEL_CHAR + 2, 50)  # room for stacked Vietnamese marks
        font.add(name, [ground])
        pen = TTGlyphPen(None)
        draw(pen, ch, 0, -27, G.LABEL_CHAR / CHAR)
        font.layers[name] = [(add(f"{name}.l0", [ground]), WHITE), (add(f"{name}.l1", pen=pen), FOREGROUND)]
        labels.append(name)

    # Multiplicities: small characters after a mark of their end.
    multiplicity, mults = [], []
    if note.multiplicity:
        for mark, name in ((PARENT_MULTIPLICITY, "mup"), (CHILD_MULTIPLICITY, "muc")):
            font.cmap[ord(mark)] = add(name)
            multiplicity.append(name)
        for ch in note.text_chars:
            pen = TTGlyphPen(None)
            draw(pen, ch, 0, 0, G.LABEL_CHAR / CHAR)
            mults.append(font.inked(add(f"mu{ord(ch)}", pen=pen)))

    # ---- visible parts ----------------------------------------------------
    h, line = G.ROW, G.LINE

    shapes = {}  # (kind, width, tile) -> the glyph whose outlines the other colours share

    def tiles(name, c, width, kind):
        """The three tiles of a header or row: Chrome's rasterizer paints a glyph
        wider than 256px after the smaller ones, which would bury the text.

        A "plain" row has no columns; a "joined" one also covers the line above it.
        An "open" row, or an open header ("hopen"), has no line below: what
        follows it belongs to the same compartment."""
        w = G.WIDTHS[width]
        t = -(-w // 3)
        fill, border = paint(c)
        # Vertical strokes: the edges, and in a row the column dividers.
        uprights = [0, w - line]
        top = 2 * line if kind == "joined" else 0  # well past the line's soft edge
        if kind == "row" and note.columns:
            uprights += [note.name_x[width] - G.DIVIDE, G.KEY_X[width] - G.DIVIDE]
        out = []
        for i, (x0, x1) in enumerate([(0, t + 2), (t, 2 * t + 2), (2 * t, w)]):
            tile = f"{name}{suffix[width]}" if i == 0 else f"{name}_{i}{suffix[width]}"
            if (kind, width, i) in shapes:
                out.append(font.recolored(tile, shapes[kind, width, i], (fill, border)))
                continue
            strokes = [] if kind in ("open", "hopen") else [rect(x0, -h, x1, -h + line)]
            if kind in ("header", "hopen"):
                strokes.append(rect(x0, -line, x1, 0))
            strokes += [rect(x, -h, x + line, top) for x in uprights if x0 <= x < x1 and (x < t + 2 or i)
                        and not (i == 2 and x < 2 * t)]
            shapes[kind, width, i] = tile
            out.append(font.colored(tile, [([rect(x0, -h, x1, top)], fill), (strokes, border)]))
        return out

    header = {(c, w): tiles(f"hdr{c}", c, w, "header") for c in C for w in W}
    painted = {(c, w): tiles(f"row_{c}", c, w, "row") for c in C for w in W}
    header_open = {} if note.columns else {(c, w): tiles(f"hopen{c}", c, w, "hopen") for c in C for w in W}
    link_kinds = ("plain", "joined")
    linked = {(kind, c, w): tiles(f"{kind}{c}", c, w, kind) for kind in link_kinds for c in C for w in W}
    # A row with a comment looks like any other: what hangs from it moves up.
    # In a class diagram the comment mark opens a row instead.
    commented = {}
    if note.columns:
        for (c, w), (first, *others) in painted.items():
            name = f"rowc_{c}{suffix[w]}"
            add(name, [p for layer, _ in font.layers[first] for p in font.polygons[layer]])
            font.layers[name] = font.layers[first]
            commented[c, w] = [name, *others]
    else:
        commented = {(c, w): tiles(f"open{c}", c, w, "open") for c in C for w in W}

    def badge(name, *keys):
        """The keys of one field; several stack, one line each."""
        size, baselines = {1: (1.0, (-115,)), 2: (0.62, (-72, -138)), 3: (0.46, (-53, -103, -153))}[len(keys)]
        pen = TTGlyphPen(None)
        for key, y in zip(keys, baselines):
            draw(pen, key, 0, y, size)
        add(name, pen=pen)
        return font.inked(name)

    pk, fk, uk = badge("pk", "PK"), badge("fk", "FK"), badge("uk", "UK")
    fku = badge("fku", "FK")  # of a `^` field
    pkuk, pkfk = badge("pkuk", "PK", "UK"), badge("pkfk", "PK", "FK")
    fkuk, pkfkuk = badge("fkuk", "FK", "UK"), badge("pkfkuk", "PK", "FK", "UK")
    badges = [pk, fk, uk, fku, pkuk, pkfk, fkuk, pkfkuk]
    if note.columns:  # a class diagram writes marker ends with these
        for mark, name in {"%": uk, "^": fku}.items():
            font.cmap[ord(mark)] = name
    tab, fk0, rel, blank = add("tab"), add("fk0"), add("rel"), add("blank")

    def loop(form, card):
        """A relationship of a table with itself, from its row's edge at x = 0: out,
        down and back, the referenced end's marker on top."""
        side, far, port = lay.LOOP_SIDE, G.LOOP, G.LOOP_PORT
        x = side * far
        legs = [hline(0, side * (far - BEND), port, G.LINE), hline(0, side * (far - BEND), -port, G.LINE),
                vline(x, BEND - port, port - BEND, G.LINE)]
        legs += [[(px + x, py + sy * port) for px, py in knee(-side, -sy, BEND, G.LINE)] for sy in (1, -1)]
        return [(legs, BLACK), *note.parent_marks(form, lambda d, w: (side * d, port + w), 2),
                *note.child_marks(card, 2, lambda d, w: (side * d, w - port))]

    selfg, slbl = add("self"), add("slbl")
    loops = {(form, card, dashes): font.colored(f"loop{a}{b}{'d' * dashes}", loop(form, card))
             for a, form in enumerate(note.parents) for b, card in enumerate(note.cards) for dashes in (0,)}
    loops.update({(form, card, 1): dashed(font, g, G.DASH, G.PERIOD, G.LINE)
                  for (form, card, _), g in list(loops.items())})

    # ---- registers --------------------------------------------------------
    ent = {(e, c): add(f"ent{e}_{c}") for e in E for c in C}
    ref = {(e, m): add(f"ref{e}_{m}") for e in E for m in HEIGHTS}
    link = {(e, m): add(f"link{e}_{m}") for e, m in ref}  # ref{e}_{m} of a relationship without a field
    R = {(e, v): add(f"R{e}_{v}") for e in E for v in range(e + 1)}
    X = [add(f"X{e}") for e in E]
    tq, orgq = add("tq"), add("orgq")
    rows = {k: add(f"row{k}") for k in ROWS}
    close = {n: add(f"cl{n}") for n in HEIGHTS}
    tn = {n: add(f"tn{n}") for n in HEIGHTS}
    pend = {(r, n): add(f"pend{r}_{n}") for r in RANKS for n in HEIGHTS}
    askR = [add(f"askR{e}") for e in E]
    askT = {(e, m): add(f"askT{e}_{m}") for e in E for m in HEIGHTS}
    dRq, dTq, chq = add("dRq"), add("dTq"), add("chq")
    dTqk = {k: add(f"dTq{k}") for k in HEIGHTS}
    ph1, ph2 = add("ph1"), add("ph2")
    sr = [add(f"sr{v}") for v in RANKS]
    dr = [add(f"dr{v}") for v in RANKS]
    ch = [add(f"ch_{k}") for k in K]
    stop = [add(f"stop{v}", advance=lay.advance(v, 0), base=True) for v in RANKS]
    stop_wide = [add(f"stop{v}w", advance=lay.advance(v, 1), base=True) for v in RANKS]
    cmq, wd, dph, dw = add("cmq"), add("wd"), add("dph"), add("Dw")
    tl = {n: add(f"tl{n}") for n in range(1, MAX_TABLE_NAME + 1)}
    centred = []  # the mark of a centred row
    if not note.columns:
        centred = [add("centre")]
        font.cmap[ord(CENTRE)] = centred[0]

    fea = Features(font)
    ctx = SimpleNamespace(font=font, fea=fea, add=add, E=E, ROWS=ROWS, HEIGHTS=HEIGHTS, K=K, C=C, RANKS=RANKS,
                          R=R, X=X, tq=tq, orgq=orgq, pend=pend, askR=askR, askT=askT, dRq=dRq, dTq=dTq, chq=chq,
                          dTqk=dTqk, ph1=ph1, ph2=ph2, sr=sr, dr=dr, ch=ch, stop=stop, parents=parents, cmq=cmq,
                          wd=wd, dw=dw, bends={}, label_anchors=[], slbl=slbl)

    twins = {}  # line glyph -> its dashed form
    wide = {}   # glyph of a narrow diagram -> its twin of a wide one

    def dash(glyphs):
        for g in glyphs:
            twins[g] = dashed(font, g, G.DASH, G.PERIOD, G.LINE)
        return [twins[g] for g in glyphs]

    def widen(narrow_glyphs, wide_glyphs):
        wide.update(zip(narrow_glyphs, wide_glyphs, strict=True))

    def decide_width():
        """`Dw` stands at the start of a wide diagram: one with a `wd` anywhere."""
        fea.lookup([f" sub {dph}' {wd} by {dw};"], see=[dph, wd])

    ends, small_ends = [], []

    def cm(at, line_to=None):
        """The four child markers, on a horizontal stroke over line_to if given,
        and their small forms."""
        for size, out in enumerate((ends, small_ends)):
            for n, card in enumerate(note.cards):
                parts = note.child_marks(card, size, at)
                if line_to:
                    parts = [([hline(*line_to, 0, G.LINE)], BLACK), *parts]
                out.append(font.colored(f"cm{n}{'s' * size}", parts))
        return list(ends), list(small_ends)

    ctx.dash, ctx.cm, ctx.parent_marks, ctx.widen, ctx.decide_width = dash, cm, note.parent_marks, widen, decide_width
    ctx.note = note
    ctx.tn, ctx.labels, ctx.lbl = tn, labels, lbl

    # ---- parse ------------------------------------------------------------
    fea.lookup([f" sub {syntax['>']} ch{ord(LETTERS[e])} {' '.join(f'ch{ord(d)}' for d in str(m))} by {ref[e, m]};"
                for e, m in ref])
    fea.lookup([f" sub ch{ord(LETTERS[e])} {syntax['[']} by {ent[e, CLASSES + e % len(THEME)]};" for e in E] +
               [f" sub ch{ord(LETTERS[e])} ch{ord(marks_of[c])} {syntax['[']} by {ent[e, c]};" for e, c in ent])
    fld, clq = add("fld"), add("clq")
    fea.lookup([one(syntax["|"], fld), one(syntax["]"], "clq"), one(syntax[":"], tab), one(syntax[";"], stop[0]),
                *([one(syntax["*"], pk)] if note.columns else [])])
    # The key marks before a field's name share one badge.
    if note.columns:
        fea.lookup([f" sub {pk} {uk} {fku} by {pkfkuk};", f" sub {pk} {uk} by {pkuk};", f" sub {pk} {fku} by {pkfk};",
                    f" sub {uk} {fku} by {fkuk};"])
    fea.lookup([f" sub {fld} {g}' by {link[key]};" for key, g in ref.items()])  # `|>`: nothing between
    # A table's relationship with itself is a row of its own.
    own = [link[e, 0] for e in E]
    fea.lookup([f" sub {fea.cls([ent[e, c] for c in C])} {link[e, 0]}' by {selfg};" for e in E],
               see=[*ent.values(), *own])
    mark_blank = fea.lookup([f" sub {fld} by {fld} {blank};"], into=[])
    fea.lookup([f" sub {fld}' lookup {mark_blank} {selfg};"])
    links = fea.cls(link.values())
    # The cell of a relationship without a field is no row. Left to right, only
    # the first one of a table: each further one is a row, marked as blank.
    first_only = [f" ignore sub {links} {fld}' {links};"] if lay.LINK_ROWS else []
    fea.lookup(first_only + [f" sub {fld}' {links} by {rel};"],
               see=[*link.values(), fld, *ent.values()])
    if lay.LINK_ROWS:
        fea.lookup([f" sub {fld}' lookup {mark_blank} {links};"])
    # Everything from `=` to the end of the field is label text.
    fea.lookup([f" sub {fea.cls([lbl] + labels)} {fea.cls(chars)}' by {fea.cls(labels)};"],
               see=chars + labels + [lbl, fld, clq, *([rel, *multiplicity] if multiplicity else [])])
    # The marks of a relationship with itself choose its loop.
    flagged = []
    for (form, card, dashes), g in loops.items():
        parts = [selfg, *([parents[form]] if note.parents[form] else []), *([fc[card]] if note.cards[card] else []),
                 *([fd] if dashes else [])]
        if len(parts) > 1:
            flagged.append((len(parts), f" sub {' '.join(parts)} by {g};"))
    fea.lookup([rule for _, rule in sorted(flagged, key=lambda x: -x[0])],
               see=[selfg, *parents.values(), *fc.values(), fd, fld, rel, clq])  # one cell's marks
    fea.lookup([one(selfg, loops[next(iter(note.parents)), next(iter(note.cards)), 0])])
    fea.lookup([f" sub {fea.cls(loops.values())} {lbl}' by {slbl};"],
               see=[*loops.values(), lbl, fld, rel])  # not the label of a later cell
    # And from `"` to the field's relationship or end is its comment.
    if note.columns:
        fea.lookup([f" sub {fea.cls([cmt] + comments)} {fea.cls(chars)}' by {fea.cls(comments)};"],
                   see=chars + comments + [cmt, fld, clq, *ref.values()])
    if note.multiplicity:
        fea.lookup([f" sub {fea.cls(multiplicity + mults)} {fea.cls(chars)}' by {fea.cls(mults)};"],
                   see=chars + mults + multiplicity + [lbl, fld, rel, clq])

    # ---- runs of characters: width of the diagram, title, condensed cells -
    plain = fea.cls(chars)
    all_ent = fea.cls(list(ent.values()))
    flags = [*parents.values(), fd, *fc.values()]
    breaks = [*ent.values(), *ref.values(), *link.values(), fld, rel, clq, tab, *badges, lbl, *flags,
              *multiplicity, *centred]

    def starts(*contexts):
        """Rules that make a run start only after one of `contexts`."""
        return [f" ignore sub {c} {plain}';" for c in contexts]

    mark_wide = fea.lookup([f" sub {g} by {g} {wd};" for g in chars], into=[])
    if note.columns:
        long_comment = fea.lookup([f" sub {cmt} by {cmt} {wd};"], into=[])
        fea.lookup([f" sub {cmt}' lookup {long_comment} {' '.join([fea.cls(comments)] * (G.NARROW_COMMENT + 1))};"],
                   see=comments + [cmt])
    # A name or type too long for the narrow columns, or a title for the narrow header.
    fea.lookup(starts(plain, tab, all_ent) +
               [f" sub {plain}' lookup {mark_wide} {' '.join([plain] * note.narrow_name)};"], see=chars + breaks)
    if note.columns:
        fea.lookup([f" sub {tab} {plain}' lookup {mark_wide} {' '.join([plain] * G.NARROW_TYPE)};"],
                   see=chars + breaks)
    fea.lookup([f" sub {all_ent} {plain}' lookup {mark_wide} {' '.join([plain] * note.narrow_title)};"],
               see=chars + breaks)
    # The length of a title centres it in its header.
    counted = []
    for n in range(MAX_TABLE_NAME, 0, -1):
        mark = fea.lookup([f" sub {g} by {tl[n]} {g};" for g in chars], into=[])
        # A centred row is counted like a title.
        counted.append(f" sub {fea.cls([*ent.values(), *centred])} {plain}' lookup {mark} "
                       f"{' '.join([plain] * (n - 1))};")
    fea.lookup(counted, see=chars + breaks)
    # A field name or type too long for its column is condensed: its first
    # character, found by counting the run, then every one that follows it.
    runs = []  # (longest run of the narrower width, the width beyond it)
    for widths in (note.name_widths, note.type_widths):
        limits = list(widths)
        runs.append([(shorter, widths[longer]) for shorter, longer in zip(limits, limits[1:])])
    name_runs, type_runs = runs
    if name_runs:
        fea.lookup(starts(fea.cls(chars + condensed), tab, all_ent, fea.cls(list(tl.values()))) +
                   [f" sub {plain}' {' '.join([plain] * least)} by {fea.cls(narrow[width])};"
                    for least, width in reversed(name_runs)], see=chars + condensed + breaks + list(tl.values()))
        fea.lookup([f" sub {tab} {plain}' {' '.join([plain] * least)} by {fea.cls(narrow[width])};"
                    for least, width in reversed(type_runs)], see=chars + condensed + breaks)
    for width, glyphs in narrow.items():
        fea.lookup([f" sub {fea.cls(glyphs)} {plain}' by {fea.cls(glyphs)};"], see=chars + glyphs + breaks)

    # Number the field rows, then tag each table's closing bracket with its count.
    all_rows = list(rows.values())
    fea.lookup([f" sub {all_ent} {fld}' by {rows[1]};"] +
               [f" sub {rows[k]} {fld}' by {rows[k + 1]};" for k in range(1, MAX_FIELDS)],
               see=list(ent.values()) + [fld] + all_rows)
    fea.lookup([f" sub {all_ent} clq' by {close[0]};"] + [f" sub {rows[k]} clq' by {close[k]};" for k in ROWS],
               see=list(ent.values()) + all_rows + ["clq"])
    tables = []
    for (e, c), g in ent.items():
        before, after = lay.table_slots(ctx, e)
        first = [dph] if e == 0 else []  # before any `wd`, after the margin
        tables.append(f" sub {g} by {' '.join([*before, *first, R[e, 0], *after, header[c, 0][0]])};")
    fea.lookup(tables)
    # Only a field's relationship has a badge.
    fea.lookup([f" sub {g} by {fk} {' '.join(lay.ref_slots(ctx, e, m))};" for (e, m), g in ref.items()] +
               [f" sub {g} by {' '.join(lay.ref_slots(ctx, e, m))};" for (e, m), g in link.items()])
    # The badge of a key mark takes the FK of the field's relationship.
    fea.lookup([f" sub {a}' {fk} by {b};" for a, b in ((pk, pkfk), (uk, fkuk), (pkuk, pkfkuk))],
               see=[pk, uk, pkuk, fk, *all_rows])
    fea.lookup([f" sub {fea.cls([pkfk, fkuk, pkfkuk])} {fk}' by {fk0};"], see=[pkfk, fkuk, pkfkuk, fk, *all_rows])
    # The row a key arrives at; 0, the header, for a relationship that is no row.
    fea.lookup([f" sub {rows[k]} {dTq}' by {dTqk[k]};" for k in ROWS] + [f" sub {rel} {dTq}' by {dTqk[0]};"],
               see=all_rows + [rel, dTq])

    # ---- ranks: rank = 1 + highest referenced rank, in declaration order ----
    all_R = list(R.values())
    for e in E:
        for v in range(e):
            fea.lookup([fea.sub("", [R[e, x]], [R[e, v + 1]], ahead=sr[v]) for x in range(v + 1)],
                       see=all_R + [sr[v]])
        mine = [R[e, v] for v in range(e + 1)]
        fea.lookup([f" sub {R[e, v]} {askR[e]}' by {sr[v]};" for v in range(e + 1)], see=mine + [askR[e]])
    fea.lookup([f" sub {fea.cls([R[e, v] for e in E if e >= v])} {dRq}' by {dr[v]};" for v in RANKS],
               see=all_R + [dRq])

    fea.lookup([f" rsub {tq}' {close[n]} by {tn[n]};" for n in HEIGHTS], see=[tq] + list(close.values()))

    # ---- one channel per foreign key --------------------------------------
    first = fea.lookup([one(chq, ch[0])], into=[])
    fea.lookup([f" sub {ch[k]} {chq}' by {ch[k + 1]};" for k in range(MAX_REFS - 1)] +
               [f" sub {chq}' lookup {first};"], see=[chq] + ch)

    def field_rows(all_top, at_top, max_top, units):
        """The absolute row of each foreign key's source and target field."""
        P = {(e, t): add(f"P{e}_{t}") for e in E for t in range(max_top + 1)}
        YS = {u: add(f"ys{u}") for u in units}
        YD = {u: add(f"yd{u}") for u in units}
        fea.lookup([fea.sub(at_top(t), [X[e]], [P[e, t]]) for e, t in P], see=all_top + X)
        for e in E:
            mine = [P[e, t] for t in range(max_top + 1)]
            fea.lookup([fea.sub(P[e, t], [askT[e, m]], [YS[t + m]]) for t in range(max_top + 1) for m in HEIGHTS],
                       see=mine + [askT[e, m] for m in HEIGHTS])
        fea.lookup([fea.sub(at_top(t), [dTqk[k]], [YD[t + k]]) for t in range(max_top + 1) for k in HEIGHTS],
                   see=all_top + list(dTqk.values()))
        return YS, YD

    ctx.field_rows = field_rows
    origins = lay.layout(ctx)

    # ---- relationship marks -----------------------------------------------
    before = ["", *(f"{g} " for g in parents.values())]  # a parent flag stands before a card flag
    cards = [f" sub {cmq}' {flag}{fc[card]} by {ends[n]};"
             for n, card in enumerate(note.cards) if card in fc for flag in before]
    fea.lookup(cards + [f" sub {cmq}' by {ends[0]};"],
               see=ch + [cmq, *parents.values(), *fc.values()])
    lay.after_marks(ctx, ends, small_ends)
    chd = [add(f"chd{k}") for k in K]
    any_card = fea.cls(list(fc.values()))
    fea.lookup([f" sub {ch[k]}' {parent}{card}{fd} by {chd[k]};" for k in K
                for parent in before for card in ("", f"{any_card} ")],
               see=ch + chd + flags)
    solid, broken = list(twins), list(twins.values())
    fea.lookup([f" sub {fea.cls(chd + broken)} {fea.cls(solid)}' by {fea.cls(broken)};"],
               see=ch + chd + solid + broken)
    bend(fea, ctx.bends, G.LINE, BLACK)

    # ---- colours, width, tiles --------------------------------------------
    narrow_rows = [painted[c, 0][0] for c in C]
    fea.lookup([f" sub {fea.cls([header[c, 0][0], painted[c, 0][0]])} {fea.cls(all_rows)}' by "
                f"{fea.cls([painted[c, 0][0]] * MAX_FIELDS)};" for c in C],
               see=[header[c, 0][0] for c in C] + narrow_rows + all_rows)
    # One rule for all colours, here and below: a rule a colour would not fit the
    # font's table of lookups.
    narrow_headers = [header[c, 0][0] for c in C]
    narrow_open = [header_open[c, 0][0] for c in C] if header_open else []
    # A header's mark first: once a row has taken its own, it no longer stands in the way.
    if narrow_open:
        fea.lookup([f" sub {fea.cls(narrow_headers)}' {cmt} by {fea.cls(narrow_open)};"],
                   see=narrow_headers + narrow_rows + [cmt])
    # Headers stand in the way too, so that no row takes the mark of a later table.
    fea.lookup([f" sub {fea.cls(narrow_rows)}' {cmt} by {fea.cls([commented[c, 0][0] for c in C])};"],
               see=narrow_rows + (narrow_headers + narrow_open if narrow_open else []) + [cmt])
    # The row before a blank one, of any colour: a skipped row would lend it.
    before_blank = [v[c, 0][0] for v in (header, painted, commented) for c in C] + narrow_open
    joined = [linked["joined", c, 0][0] for c in C]
    rows_of, joined_of = fea.cls(narrow_rows), fea.cls(joined)
    fea.lookup([f" sub {fea.cls([header[c, 0][0] for c in C] + narrow_open)} {rows_of}' {blank} by {joined_of};",
                f" sub {joined_of} {blank} {rows_of}' {blank} by {joined_of};",
                f" sub {rows_of}' {blank} by {fea.cls([linked['plain', c, 0][0] for c in C])};"],
               see=before_blank + joined + [blank])
    variants = [header, painted, commented] + [{(c, w): linked[kind, c, w] for c in C for w in W}
                                               for kind in link_kinds] + ([header_open] if header_open else [])
    widen([v[c, 0][0] for v in variants for c in C], [v[c, 1][0] for v in variants for c in C])
    widen(stop, stop_wide)
    narrow_glyphs, wide_glyphs = list(wide), list(wide.values())
    fea.lookup([f" sub {fea.cls([dw, *wide_glyphs])} {fea.cls(narrow_glyphs)}' by {fea.cls(wide_glyphs)};"],
               see=[dw] + [g for g in narrow_glyphs + wide_glyphs if g not in font.bases])
    blocks = [block for v in variants for block in v.values()]
    fea.lookup([f" sub {block[0]} by {' '.join(block)};" for block in blocks])

    # ---- positioning ------------------------------------------------------
    headers = [header[c, w][0] for c in C for w in W]
    by_width = [[v[c, w][0] for v in variants[1:] for c in C] for w in W]
    firsts = headers + by_width[0] + by_width[1]
    raised = [[commented[c, w][0] for c in C] if note.columns else [] for w in W]
    level = [g for g in firsts if g not in set(raised[0] + raised[1])]
    rest = list(dict.fromkeys(g for block in blocks for g in block[1:]))
    # Everything hangs off a row's first tile: the mark filter skips the other tiles.
    fea.attach(firsts, [(origins, 0, 0), (firsts, 0, -G.ROW)])
    fea.attach(rest, [(firsts, 0, 0), (rest, 0, 0)])
    fea.attach(badges, [(by_width[w], G.KEY_X[w], 0) for w in W] + [(badges, 0, 0)])
    if note.columns:
        fea.attach([tab], [(level, G.TYPE_X, 0), (raised[0] + raised[1], G.TYPE_X, G.RAISE)])
    # A title is centred in its header; a centred row in its row.
    titled = [[header[c, w][0] for c in C] + ([] if note.columns else by_width[w]) for w in W]
    fea.attach_values(tl, [(titled[w], lambda n, w=w: ((G.WIDTHS[w] - n * G.CHAR) // 2, 0)) for w in W])
    text = chars + condensed
    fea.attach(text, [([g for g in by_width[w] if g in level], note.name_x[w], 0) for w in W] +
               [(raised[w], note.name_x[w], G.RAISE) for w in W if raised[w]] +
               [([tab], 0, 0), (list(tl.values()), 0, 0), (chars, G.CHAR, 0)] +
               [(glyphs, width, 0) for width, glyphs in narrow.items()])
    if note.columns:
        fea.attach([cmt], [(raised[w], note.name_x[w], 0) for w in W])
        fea.attach(comments, [([cmt], 0, 0), (comments, G.COMMENT_CHAR, 0)])
    fea.attach(list(loops.values()), [(by_width[w], G.WIDTHS[w] if lay.LOOP_SIDE > 0 else 0, -G.LOOP_DOWN)
                                      for w in W])
    fea.attach([slbl], [(by_width[w], G.TYPE_X, -G.LOOP_DOWN) for w in W])
    # Last: everything a label hangs from is placed by now.
    fea.attach(labels, [*ctx.label_anchors, ([slbl], 0, 0), (labels, G.LABEL_CHAR, 0)])
    if note.multiplicity:
        # Beside the marker at its end of the line.
        lows, parent_ends = ctx.line_ends
        fea.attach(["muc"], [(lows, 75, 40)])
        fea.attach(["mup"], [(parent_ends, 75, -100)])
        fea.attach(mults, [(multiplicity, 0, 0), (mults, G.LABEL_CHAR, 0)])
    return font, fea


def build():
    example = (ROOT / "examples" / "ecommerce.mmd").read_text(encoding="utf-8")
    left_to_right = example.replace("erDiagram", "erDiagram\n  direction LR", 1)
    classes = (ROOT / "examples" / "shapes-classes.mmd").read_text(encoding="utf-8")
    for lay, note, path, family, source in ((erd_tb, ERD, FONT, "erDiagram", example),
                                            (erd_lr, ERD, FONT_LR, "erDiagram LR", left_to_right),
                                            (erd_tb, CLASS, FONT_CLASS, "classDiagram", classes)):
        font, fea = glyphs_and_rules(lay, note)
        compile_font(font, fea, path, family=family, ascent=lay.ASCENT, example=text_of(source),
                     demo_path=OUT / f"{path.stem}.html", ink=INK, palette=note.palette)


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:  # the fonts are apart: built side by side
        jobs = [pool.submit(build), pool.submit(seq_build.build),
                *(pool.submit(flow_build.build, direction, kind)
                  for kind in flow_build.KINDS for direction in flow_geometry.DIRECTIONS)]
        for job in jobs:
            job.result()
    write_playground()
