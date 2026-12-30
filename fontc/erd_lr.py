"""Left-to-right ERD layout: tables in columns by rank, stacked downward.

Lines use the gutters between columns and the highway lanes above all tables.
Glyph order of one foreign key: fk sr dr ch Do h2 cm c So h1 a b
"""
from . import geometry as G
from .core import BEND, BLACK, hline, one, vline
from .schema import MAX_FIELDS, MAX_REFS, PARENTS

ASCENT = G.ASCENT
LINK_ROWS = True  # lines meet key rows: the first relationship without a field, the header
LOOP_SIDE = -1  # of the box: the lines of a row's keys leave on the right
advance = G.advance


def table_slots(c, e):
    """Registers between a table's rank and its header."""
    return [], [c.tq, c.X[e], c.orgq]


def ref_slots(c, e, m):
    """Registers of one foreign key to row m of table e."""
    return [c.askR[e], c.dRq, c.chq, c.dTq, c.ph2, c.cmq, c.add("pc"), c.add("pcr"), c.askT[e, m], c.ph1, c.add("pa"), c.add("par"),
            c.add("pb")]


def parent_stub(c, channel, form):
    """From the source table's right edge at x = 0 to the turn at `channel`, with
    the marker of its referenced end. One row sends lines of one form only:
    `separate_ports`."""
    return [([hline(0, channel - BEND, 0, G.LINE)], BLACK), *c.parent_marks(form, lambda d, w: (d, w))]


def after_marks(c, ends, small_ends):
    """Left to right, every key has its own row: all markers are large."""


def layout(c):
    font, fea, add = c.font, c.fea, c.add
    E, HEIGHTS, K, RANKS = c.E, c.HEIGHTS, c.K, c.RANKS
    orgq, pend, sr, dr, ch, ph1, ph2 = c.orgq, c.pend, c.sr, c.dr, c.ch, c.ph1, c.ph2
    pa, pb, pc, par, pcr = add("pa"), add("pb"), add("pc"), add("par"), add("pcr")
    fea.lookup([f" sub {c.R[e, r]} {c.tn[n]}' by {pend[r, n]};" for (e, r) in c.R for n in HEIGHTS],
               see=list(c.R.values()) + list(c.tn.values()))

    # ---- visible parts ----------------------------------------------------
    stubs_of = {form: [font.colored(f"h1{n or ''}_{k}", parent_stub(c, G.channel(k), form)) for k in K]
                for n, form in enumerate(PARENTS)}
    h1 = [g for glyphs in stubs_of.values() for g in glyphs]
    line = lambda name, part: font.colored(name, [([part], BLACK)])
    h2 = [line(f"h2_{k}", hline(G.channel(k) + BEND, G.GUTTER - G.ZONE, 0, G.LINE)) for k in K]
    # A vertical runs in the channel of its key, where it hangs from the stub. A
    # line that skips a column goes up to the tables' top, on to its highway lane,
    # along it, and down the same way.
    span_max = G.UNITS[-1] - G.UNITS[0]
    DY = range(-span_max, span_max + 1)
    num = lambda v: f"m{-v}" if v < 0 else str(v)
    vert = lambda name, y0, y1: line(name, vline(0, y0, y1, G.LINE))
    bends = {}  # piece -> its corners, for `bend`
    V = {}
    for d in DY:
        end = -d * G.ROW - 2 * G.PORT  # never 0: a line always turns in its channel
        s = 1 if end > 0 else -1
        V[d] = vert(f"v{num(d)}", s * BEND, end - s * BEND)
        bends[V[d]] = [(0, 0, -1, s, BEND), (0, end, 1, -s, BEND)]
    up_out = {u: vert(f"uo{u}", BEND, -G.port_out(u)) for u in G.UNITS}
    up_in = {u: vert(f"ui{u}", BEND, -G.port_in(u)) for u in G.UNITS}
    bends.update({g: [(0, 0, -1, 1, BEND)] for g in up_out.values()})
    bends.update({g: [(0, 0, 1, 1, BEND)] for g in up_in.values()})
    # A riser turns into its highway lane: rightwards at the source, back at the target.
    riser_out = {k: vert(f"ro{k}", 0, G.highway(k) - BEND) for k in K}
    riser_in = {k: vert(f"ri{k}", 0, G.highway(k) - BEND) for k in K}
    for sx, risers in ((1, riser_out), (-1, riser_in)):
        bends.update({g: [(0, G.highway(k), sx, -1, BEND)] for k, g in risers.items()})
    W = range(len(G.WIDTHS))
    hw, hw_wide = [{j: line(f"hw{j}{'w' * w}", hline(BEND, (j - 1) * (G.WIDTHS[w] + G.GUTTER) - BEND, 0, G.LINE))
                    for j in range(2, G.RANKS)} for w in W]

    ends, _ = c.cm(lambda d, w: (G.GUTTER - d, w), line_to=(G.GUTTER - G.ZONE, G.GUTTER))
    c.decide_width()
    d1, d2, cm = c.dash(h1), c.dash(h2), list(ends)
    cm += c.dash(cm)
    segments = [V, up_out, up_in, riser_out, riser_in, hw, hw_wide]
    twin = dict(zip([g for part in segments for g in part.values()],
                    c.dash([g for part in segments for g in part.values()])))
    both = lambda part: [g for plain in part.values() for g in (plain, twin[plain])]
    c.bends.update({g: turns for piece, turns in bends.items() for g in (piece, twin[piece])})
    c.widen(both(hw), both(hw_wide))

    # ---- registers --------------------------------------------------------
    max_top = lambda r: (G.RANKS - 1 - r) * (MAX_FIELDS + 2)
    top = {(r, t, n): add(f"top{r}_{t}_{n}") for r in RANKS for t in range(max_top(r) + 1) for n in HEIGHTS}
    O = {(r, t): add(f"O{r}_{t}") for r in RANKS for t in range(max_top(r) + 1)}
    span = {j: add(f"span{j}") for j in range(1, G.RANKS)}
    S = {(s, u): add(f"S{s}_{u}") for s in RANKS for u in G.UNITS}
    D = {(d, u): add(f"D{d}_{u}") for d in RANKS[1:] for u in G.UNITS}
    dy = {d: add(f"dy{num(d)}") for d in DY}

    # ---- stacking: top = sum of (rows + 2) of earlier tables of that rank ----
    for r in RANKS:
        here = [pend[r, n] for n in HEIGHTS]
        done = [top[r, t, n] for t in range(max_top(r) + 1) for n in HEIGHTS]
        rules = []
        for t in range(2, max_top(r) + 1):
            above = [top[r, t - m - 2, m] for m in HEIGHTS if t - m - 2 >= 0]
            if above:
                rules.append(fea.sub(fea.cls(above), here, [top[r, t, n] for n in HEIGHTS]))
        first = fea.lookup([one(pend[r, n], top[r, 0, n]) for n in HEIGHTS], into=[])
        rules.append(f" sub {fea.cls(here)}' lookup {first};")
        fea.lookup(rules, see=here + done)

    all_top = list(top.values())
    at_top = lambda t: fea.cls([g for (r, u, n), g in top.items() if u == t])
    YS, YD = c.field_rows(all_top, at_top, G.MAX_TOP, G.UNITS)
    fea.lookup([fea.sub(fea.cls([top[r, t, n] for n in HEIGHTS]), [orgq], [O[r, t]]) for r, t in O],
               see=all_top + [orgq])

    # ---- relationships: pick geometry per channel -------------------------
    fea.lookup([fea.sub(sr[s], [YS[u]], [S[s, u]]) for s, u in S], see=sr + list(YS.values()))
    fea.lookup([fea.sub(dr[d], [YD[u]], [D[d, u]]) for d, u in D], see=dr + list(YD.values()))
    fea.lookup([f" sub {sr[s]} {dr[d]}' by {span[d - s]};" for s in RANKS for d in RANKS if d > s],
               see=sr + dr)
    fea.lookup([f" sub {ch[k]} {ph1}' {flag} by {stubs_of[form][k]};" for form, flag in c.parents.items() for k in K] +
               [f" sub {ch[k]} {ph1}' by {stubs_of['||'][k]};" for k in K], see=ch + [ph1, *c.parents.values()])
    fea.lookup([f" sub {ch[k]} {ph2}' by {h2[k]};" for k in K], see=ch + [ph2])

    spans = list(span.values())
    long_span = fea.cls(spans[1:])
    all_S, all_D = list(S.values()), list(D.values())
    S_at = {u: fea.cls([S[s, u] for s in RANKS]) for u in G.UNITS}
    D_at = {u: fea.cls([D[d, u] for d in RANKS[1:]]) for u in G.UNITS}
    fea.lookup([fea.sub(f"{long_span} {fea.cls(ch)} {S_at[u]}", [pa], [up_out[u]]) for u in G.UNITS],
               see=spans + ch + all_S + [pa])
    fea.lookup([fea.sub(f"{long_span} {fea.cls(ch)} {D_at[u]}", [pc], [up_in[u]]) for u in G.UNITS],
               see=spans + ch + all_D + [pc])
    for placeholder, riser in ((par, riser_out), (pcr, riser_in)):
        fea.lookup([fea.sub(f"{long_span} {ch[k]}", [placeholder], [riser[k]]) for k in K],
                   see=spans + ch + [placeholder])
    fea.lookup([fea.sub(span[j], [pb], [hw[j]]) for j in hw], see=spans + [pb])
    # Adjacent columns: one vertical segment between the two ports.
    for source in G.UNITS:
        fea.lookup([fea.sub(f"{D_at[u]} {S_at[source]}", [pa], [dy[u - source]]) for u in G.UNITS],
                   see=all_D + all_S + [pa])
    fea.lookup([fea.sub(span[1], [dy[d]], [V[d]]) for d in DY], see=spans + list(dy.values()))

    # ---- canvas width -----------------------------------------------------
    for v in RANKS[1:]:
        at_rank = [c.R[e, v] for e in E if e >= v]
        fea.lookup([f" sub {fea.cls(at_rank)} {c.stop[0]}' by {c.stop[v]};",
                    ] + [f" sub {fea.cls(at_rank)} {c.stop[u]}' by {c.stop[v]};" for u in range(1, v)],
                   see=at_rank)

    # ---- positioning ------------------------------------------------------
    pos = []
    for w in W:
        width = G.WIDTHS[w]
        for glyphs, x, y in ((O, lambda r: G.column_x(r, w), lambda t: -t * G.ROW),
                             (S, lambda s: G.column_x(s, w) + width, G.port_out),
                             (D, lambda d: G.column_x(d, w) - G.GUTTER, G.port_in)):
            twins = {key: add(f"{g}w") for key, g in glyphs.items()} if w else glyphs
            if w:
                c.widen(list(glyphs.values()), list(twins.values()))
            pos += [f" pos {g} <{x(r)} {y(t)} 0 0>;" for (r, t), g in twins.items()]
    fea.lookup(pos, into=fea.dist)
    origins = list(O.values()) + [f"{g}w" for g in O.values()]
    all_S += [f"{g}w" for g in all_S]
    all_D += [f"{g}w" for g in all_D]
    wires = h1 + h2 + cm + d1 + d2
    fea.attach(wires, [(all_S + all_D, 0, 0), (wires, 0, 0)])
    stubs = [([g for glyphs in (*stubs_of.values(), d1) for g in glyphs[k::MAX_REFS]], G.channel(k), 0) for k in K]
    fea.attach(both(V) + both(up_out), stubs)
    fea.attach(both(up_in), [([h2[k], d2[k]], G.channel(k), 0) for k in K])
    fea.attach(both(riser_out) + both(riser_in), [([g, twin[g]], 0, -G.port_out(u)) for u, g in up_out.items()] +
               [([g, twin[g]], 0, -G.port_in(u)) for u, g in up_in.items()])
    fea.attach(both(hw) + both(hw_wide), [([g, twin[g]], 0, G.highway(k)) for k, g in riser_out.items()])
    # Labels start at the left of the strip before the target table.
    c.label_anchors.append((cm, G.GUTTER - G.ZONE, 0))
    return origins
