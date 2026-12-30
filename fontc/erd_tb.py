"""Top-to-bottom ERD layout: tables in centred rows by rank, lines between their edges.

A line leaves the bottom edge of the referenced table and enters the top edge of
the referencing table. A table that references nothing sits just above its
nearest child. In the gap above a rank, every line into that rank has its own
horizontal lane; below the lanes only the last verticals run, so a label there
touches nothing but its own line. A line that skips a rank goes down a channel
left of all tables.

A table edge with many keys has small markers.

The shaped run starts with a spine of registers per rank, which finds each
rank's width, height and lane count and sums them into its top row. Each table
and each foreign key then copies the values it needs and turns them into glyphs.
"""
from . import geometry as G
from .core import BEND, BLACK, Registers, hline, num, vline
from .schema import MAX_FIELDS, MAX_INCOMING, MAX_LABEL, MAX_REFS, MAX_TABLES

ASCENT = G.TB_ASCENT
LINK_ROWS = False  # lines meet table edges
LOOP_SIDE = 1  # of the box: no line runs beside a row here
advance = G.down_advance

E = range(MAX_TABLES)
RANKS = range(G.RANKS)
ROWS = range(1, MAX_FIELDS + 1)                 # fields or keys of a table, counted
HEIGHTS = range(MAX_FIELDS + 1)                 # its rows
K = range(MAX_REFS)
COUNT = range(MAX_REFS + 1)                     # how many keys
LANES = range(MAX_REFS)
EDGE = range(MAX_INCOMING)                      # keys on one table edge, referenced end
TOPS = range(G.MAX_Y + 1)                       # row unit
BANDS = range(G.band(1), G.band(MAX_REFS) + 1)
SLOTS = range(2 * MAX_TABLES - 1)               # table position, in half pitches
W = range(len(G.WIDTHS))
# Furthest a port is from the middle of its edge, and the port positions in the
# diagram, in units from its left margin.
SIDE = max(map(max, G.SPREAD))
XS = range(SLOTS[-1] * max(G.SLOT) + max(G.CENTRE) + SIDE + 1)

TABLE = ("rt", "cq", "ncq", "nfq", "npq", "tq", "hq", "stq", "peq", "topq", "orgq", "orgyq", "buq")
# In paint order from `dxq` on. Everything before it only carries values.
KEY = ("keq", "aq", "amq", "prq", "dq", "dmq", "piq", "pmxq", "ciq", "cmxq", "pnq", "cnq", "psq", "csq",
       "k1q", "k2q", "lrq", "sdq", "daq", "ddq", "puq", "gdq", "gbq", "gtq", "gnq", "vgq", "vhq",
       "dxq", "dyq", "lowq", "viq", "cmq", "hzq", "stkq", "cxq", "cyq", "cdlq", "midq", "calq",
       "sxq", "syq", "vsq", "hzdq", "stdq", "pmq")
SPINE = ("spn", "spm", "spo", "spq", "spt", "spa", "spd", "spb", "spy", "spz")


def table_slots(c, e):
    spine = []
    if e == 0:
        # The margin is a base glyph: it moves all that follows to the right.
        spine = [c.add("mg", advance=G.TB_MARGINS[0], base=True)]
        spine += [c.add(f"{n}{r}") for r in RANKS for n in SPINE]
    return spine, [c.tq if n == "tq" else c.add(f"{n}{e}") for n in TABLE]


def ref_slots(c, e, m):
    """Registers of one foreign key to table e."""
    special = {"cmq": c.cmq}
    per_parent = ("keq", "prq", "piq", "pmxq", "pnq", "psq", "puq")
    return [c.askR[e], c.dRq, c.chq] + [special.get(n) or c.add(f"{n}{e}" if n in per_parent else n)
                                        for n in KEY]


def layout(c):
    font, fea, add = c.font, c.fea, c.add
    R, dr, ch, pend, tn = c.R, c.dr, c.ch, c.pend, c.tn
    cls = fea.cls

    regs = Registers(fea, add)
    family, every, rule, lookup = regs.family, regs.every, regs.rule, regs.lookup
    copy, combine, count, maximum, announce = regs.copy, regs.combine, regs.count, regs.maximum, regs.announce

    q = {(n, e): f"{n}{e}" for e in E for n in TABLE + KEY}
    spine = {(n, r): f"{n}{r}" for r in RANKS for n in SPINE}

    # ---- ranks: a table that references nothing drops to above its children -
    kd = {e: family(f"kd{e}_", RANKS) for e in E}
    for e in E:
        lookup([rule([[dr[d]]], q["keq", e], kd[e][d]) for d in RANKS], [*dr, q["keq", e]])
        maximum([kd[e][d] for d in reversed(RANKS)])
    F = {e: family(f"F{e}_", RANKS) for e in E}
    for e in E:
        lookup([f" rsub {R[e, 0]} {q['rt', e]}' {kd[e][d]} by {F[e][d - 1]};" for d in RANKS[1:]],
               [R[e, 0], q["rt", e], *kd[e].values()])
        mine = [R[e, v] for v in range(e + 1)]
        lookup([rule([[R[e, v]]], q["rt", e], F[e][v]) for v in range(e + 1)], mine + [q["rt", e]])
    all_F = every(F.values())

    # ---- columns, and the width of each rank ------------------------------
    cqr = {r: add(f"cqr{r}") for r in RANKS}
    oc = {r: family(f"oc{r}_", E) for r in RANKS}
    nm = {r: family(f"nm{r}_", E) for r in RANKS}
    for e in E:
        copy({r: F[e][r] for r in RANKS}, q["cq", e], cqr)
    for r in RANKS:
        count([oc[r][j] for j in E], cqr[r])
    all_oc = every(oc.values())
    lookup([rule([[oc[r][j]]], q["ncq", e], nm[r][j]) for r in RANKS for j in E for e in E],
           all_oc + [q["ncq", e] for e in E])
    sn = {r: family(f"sn{r}_", range(MAX_TABLES + 1)) for r in RANKS}
    mx = {r: family(f"mx{r}_", range(MAX_TABLES + 1)) for r in RANKS}
    for r in RANKS:
        maximum([nm[r][j] for j in E])
        announce(spine["spn", r], nm[r], {j: sn[r][j + 1] for j in E})
        lookup([rule([], spine["spn", r], sn[r][0])], [spine["spn", r]])
        copy({n: sn[r][n] for n in sn[r]}, spine["spm", r], mx[r])
    lookup([f" rsub {cls([mx[r][a] for a in range(b)])}' {mx[r + 1][b]} by {cls([mx[r][b]] * b)};"
            for r in RANKS[:-1] for b in range(1, MAX_TABLES + 1)], every(mx.values()))
    widest = {n: mx[0][n] for n in mx[0] if n}
    wide = family("wide", widest)
    off = {r: family(f"off{r}_", range(MAX_TABLES)) for r in RANKS}
    for r in RANKS:
        copy(widest, spine["spo", r], wide)
        combine(wide, sn[r], spine["spq", r], off[r], lambda m, n: m - n)

    slot = family("slot", SLOTS)
    sj = {r: family(f"sj{r}_", E) for r in RANKS}
    lookup([rule([[oc[r][j]]], q["stq", e], sj[r][j]) for r in RANKS for j in E for e in E],
           all_oc + [q["stq", e] for e in E])
    for r in RANKS:
        for o in off[r]:
            js = [j for j in E if o + 2 * j in slot]
            lookup([rule([off[r][o]], [sj[r][j] for j in js], [slot[o + 2 * j] for j in js])],
                   [off[r][o], *sj[r].values()])
    se = {e: family(f"se{e}_", SLOTS) for e in E}
    for e in E:
        copy(slot, q["peq", e], se[e])

    # ---- heights ----------------------------------------------------------
    lookup([rule([[F[e][r]]], tn[n], pend[r, n]) for e in E for r in RANKS for n in HEIGHTS],
           all_F + list(tn.values()))
    hc = family("hc", HEIGHTS)
    lookup([rule([[pend[r, n] for r in RANKS]], q["hq", e], hc[n]) for e in E for n in HEIGHTS],
           list(pend.values()) + [q["hq", e] for e in E])
    hs = {r: family(f"hs{r}_", HEIGHTS) for r in RANKS}
    for r in RANKS:
        maximum([pend[r, n] for n in HEIGHTS])
        announce(spine["spt", r], {n: pend[r, n] for n in HEIGHTS}, hs[r])

    # ---- lanes: keys into each rank, and keys that leave it for a later one
    aqr = {d: add(f"aqr{d}") for d in RANKS}
    lc = {d: family(f"lc{d}_", LANES) for d in RANKS}
    am = {d: family(f"am{d}_", LANES) for d in RANKS}
    copy({d: dr[d] for d in RANKS}, "aq", aqr)
    for d in RANKS:
        count([lc[d][l] for l in LANES], aqr[d])
    all_lc = every(lc.values())
    lookup([rule([[lc[d][l]]], "amq", am[d][l]) for d in RANKS for l in LANES], all_lc + ["amq"])

    PR = family("PR", RANKS)
    for e in E:
        copy(F[e], q["prq", e], PR)
    dqr = {r: add(f"dqr{r}") for r in RANKS}
    near = add("near")
    lookup([rule([[dr[d]], [PR[r]]], "dq", dqr[r] if d - r > 1 else near) for d in RANKS for r in RANKS if d > r],
           [*dr, *PR.values(), "dq"])
    far = {r: family(f"far{r}_", LANES) for r in RANKS}
    for r in RANKS:
        count([far[r][l] for l in LANES], dqr[r])
    all_far = every(far.values())
    dm = {r: family(f"dm{r}_", LANES) for r in RANKS}
    lookup([rule([[far[r][l]]], "dmq", dm[r][l]) for r in RANKS for l in LANES], all_far + ["dmq"])

    na = {d: family(f"na{d}_", COUNT) for d in RANKS}
    nd = {d: family(f"nd{d}_", COUNT) for d in RANKS}
    B = {d: family(f"B{d}_", BANDS) for d in RANKS}
    for d in RANKS:
        maximum([am[d][l] for l in LANES])
        announce(spine["spa", d], am[d], {l: na[d][l + 1] for l in LANES})
        lookup([rule([], spine["spa", d], na[d][0])], [spine["spa", d]])
        if d:
            maximum([dm[d - 1][l] for l in LANES])
            announce(spine["spd", d], dm[d - 1], {l: nd[d][l + 1] for l in LANES})
        lookup([rule([], spine["spd", d], nd[d][0])], [spine["spd", d]])
        combine({a: na[d][a] for a in COUNT if a}, nd[d], spine["spb", d], B[d],
                lambda a, b: G.band(a + b) if a + b <= MAX_REFS else None)

    # ---- the top row of each rank -----------------------------------------
    yr = {r: family(f"yr{r}_", TOPS) for r in RANKS}
    bot = {r: family(f"bot{r}_", TOPS) for r in RANKS}
    lookup([rule([], spine["spy", 0], yr[0][0])], [spine["spy", 0]])
    for r in RANKS:
        if r:
            combine(B[r], bot[r - 1], spine["spy", r], yr[r], lambda b, y: y + b, tag="sumy")
        combine(hs[r], yr[r], spine["spz", r], bot[r], lambda h, y: y + h + 1, tag="sumz")

    # ---- table origins and bottom rows ------------------------------------
    top = family("tt", TOPS)
    topr = {r: add(f"topr{r}") for r in RANKS}
    for e in E:
        copy(F[e], q["topq", e], topr)
    for r in RANKS:
        copy(yr[r], topr[r], top)
    # A table's origin: its x from the slot glyph, its row from the next one.
    Ox, Oy = family("Ox", SLOTS), family("Oy", TOPS)
    for e in E:
        copy(slot, q["orgq", e], Ox)
        copy(top, q["orgyq", e], Oy)
    bu = {e: family(f"bu{e}_", TOPS) for e in E}
    for e in E:
        combine(hc, top, q["buq", e], bu[e], lambda h, y: y + h + 1, tag="sumb")

    # ---- ports: order among the keys of one table edge --------------------
    pi = {e: family(f"pi{e}_", EDGE) for e in E}
    pmx = {e: family(f"pmx{e}_", EDGE) for e in E}
    pnv = family("pnv", range(1, MAX_INCOMING + 1))
    npv = {e: family(f"np{e}_", range(1, MAX_INCOMING + 1)) for e in E}
    for e in E:
        count([pi[e][i] for i in EDGE], q["piq", e])
        copy(pi[e], q["pmxq", e], pmx[e])
        maximum([pmx[e][i] for i in EDGE])
        announce(q["npq", e], pmx[e], {i: npv[e][i + 1] for i in EDGE})
    ci = family("ci", ROWS)
    cmx = family("cmx", ROWS)
    nfv = family("nfv", ROWS)
    cnv = family("cnv", ROWS)
    count([ci[i] for i in ROWS], "ciq", all_F)
    copy(ci, "cmxq", cmx)
    maximum([cmx[i] for i in ROWS], all_F)
    for e in E:
        announce(q["nfq", e], cmx, nfv, all_F)

    # ---- width: too many keys on a table edge for a narrow table ----------
    crowded = [nfv[n] for n in ROWS if n > G.NARROW_KEYS]
    crowded += [npv[e][n] for e in E for n in npv[e] if n > G.NARROW_INCOMING]
    fea.lookup([f" sub {g} by {g} {c.wd};" for g in crowded])
    c.decide_width()
    for e in E:
        copy(npv[e], q["pnq", e], pnv)
    copy(nfv, "cnq", cnv)
    # A port's offset from the middle of its edge, for each width.
    offsets = lambda i, n, end: tuple(G.port(i, n, end, w) for w in W) if i < n else None
    pairs = sorted({offsets(i, n, end) for end in (0, 1) for n in range(1, MAX_INCOMING + 1) for i in range(n)})
    k1 = family("k1_", pairs)
    k2 = family("k2_", pairs)
    combine({i: [pi[e][i] for e in E] for i in EDGE}, pnv, "k1q", k1, lambda i, n: offsets(i, n, 0))
    at = {i - 1: ci[i] for i in ROWS}
    combine(at, cnv, "k2q", k2, lambda i, n: offsets(i, n, 1))
    rowed = family("lr", [(a, b) for a in range(2) for b in range(2)])
    combine(at, cnv, "lrq", rowed, lambda i, n: tuple(G.label_row(i, n, w) for w in W) if i < n else None)
    lr = family("lrw", range(2))
    lookup([rule([c.dw], g, lr[v[1]]) for v, g in rowed.items()] + [rule([], g, lr[v[0]]) for v, g in rowed.items()],
           [c.dw, *rowed.values()])

    # ---- where each key starts and ends -----------------------------------
    ps, cs = family("ps", SLOTS), family("cs", SLOTS)
    for e in E:
        copy(se[e], q["psq", e], ps)
    copy(slot, "csq", cs)

    def by_width(source, name, value):
        """Turn each glyph source[v] into one that also says the width."""
        out = family(name, [(w, value(v, w)) for w in W for v in source])
        lookup([rule([c.dw], g, out[1, value(v, 1)]) for v, g in source.items()] +
               [rule([], g, out[0, value(v, 0)]) for v, g in source.items()], [c.dw, *source.values()])
        return out

    # How far the source port is right of the target port, for neighbouring ranks.
    SD = range(-SLOTS[-1], SLOTS[-1] + 1)
    sd = family("sd", SD)
    combine(ps, cs, "sdq", sd, lambda a, b: a - b)
    X = family("X", XS)
    Sx = family("Sx", XS)
    centre = lambda s, w: s * G.SLOT[w] + G.CENTRE[w]
    cm = by_width(cs, "cm_", centre)
    combine(cm, k2, "dxq", X, lambda b, k: b[1] + k[b[0]])
    pm = by_width(ps, "pm_", centre)
    combine(pm, k1, "sxq", Sx, lambda b, k: b[1] + k[b[0]])
    apart = by_width(sd, "sw", lambda s, w: s * G.SLOT[w])
    DA = range(-SLOTS[-1] * max(G.SLOT) - SIDE, SLOTS[-1] * max(G.SLOT) + SIDE + 1)
    da = family("da", [(w, v) for w in W for v in DA])
    combine(k1, apart, "daq", da, lambda k, b: (b[0], b[1] + k[b[0]]))
    DD = range(DA[0] - SIDE, DA[-1] + SIDE + 1)
    dd = family("dd", DD)
    combine(k2, da, "ddq", dd, lambda k, a: a[1] - k[a[0]], glyph_form=True)

    # ---- the rows of each key ---------------------------------------------
    pu = family("pu", TOPS)
    for e in E:
        copy(bu[e], q["puq", e], pu)
    gdr = {d: add(f"gdr{d}") for d in RANKS}
    gbr = {d: add(f"gbr{d}") for d in RANKS}
    gnr = {r: add(f"gnr{r}") for r in RANKS}
    Yd, Yn = family("Yd", TOPS), family("Yn", TOPS)
    band = family("bnd", BANDS)
    copy({d: dr[d] for d in RANKS}, "gdq", gdr)
    copy({d: dr[d] for d in RANKS}, "gbq", gbr)
    copy(PR, "gnq", gnr)
    for d in RANKS:
        copy(yr[d], gdr[d], Yd)
        copy(B[d], gbr[d], band)
        if d + 1 in RANKS:
            copy(yr[d + 1], gnr[d], Yn)
    gt = family("gt", TOPS)
    combine(Yd, band, "gtq", gt, lambda y, b: y - b)
    # Rows from the source's bottom to its own gap: to the lanes of the next
    # rank, or for a line that skips ranks, to the top of the next rank.
    VG, VH = range(MAX_FIELDS + 1), range(1, G.band(MAX_REFS) + MAX_FIELDS + 2)
    vg, vh = family("vg", VG), family("vh", VH)
    combine(pu, gt, "vgq", vg, lambda u, t: t - u, guard=[[near]], barrier=all_far)
    combine(pu, Yn, "vhq", vh, lambda u, y: y - u, guard=[all_far], barrier=[near])

    # ---- visible parts ----------------------------------------------------
    def line(name, part):
        return font.colored(name, [([part], BLACK)])

    vert = lambda y0, y1: vline(0, y0, y1, G.LINE)
    hor = lambda x0, x1: hline(x0, x1, 0, G.LINE)

    # Two names of one stroke: `lowj` hangs NUDGE right of its port.
    low, lowj = line("low", vert(0, G.LOW)), line("lowj", vert(0, G.LOW))
    vi = {(b, l): line(f"vi{b}_{l}", vert(0, G.rise(b, l) - BEND)) for b in BANDS for l in LANES
          if G.rise(b, l) > 0}
    vs = {(g, l): line(f"vs{g}_{l}", vert(BEND - G.drop(g, l), 0)) for g in VG for l in LANES}
    vsl = {(u, l): line(f"vsl{u}_{l}", vert(BEND - G.leave(u, l), 0)) for u in VH for l in LANES
           if G.leave(u, l) > 0}
    bends = {}  # piece -> its corners, for `bend`
    # From the target's lane to the source port; from a port to the left margin.
    hzj = {}
    for v in DD:
        if not v:  # a straight line: the piece that fills the lane's crossing
            hzj[v] = line("hzj0", vert(-BEND, BEND))
            continue
        end = v * G.UNIT - G.NUDGE
        s = 1 if end > 0 else -1
        hzj[v] = line(f"hzj{num(v)}", hor(s * BEND, end - s * BEND))
        bends[hzj[v]] = [(0, 0, s, -1, BEND), (end, 0, -s, 1, BEND)]
    hzl = {m: line(f"hzl{m}", hor(-m * G.UNIT - G.NUDGE, -BEND)) for m in XS if m}
    hzm = {m: line(f"hzm{m}", hor(-m * G.UNIT, -BEND)) for m in XS if m}
    bends.update({g: [(0, 0, -1, -1, BEND)] for g in hzl.values()})
    bends.update({g: [(0, 0, -1, 1, BEND)] for g in hzm.values()})
    # To the channel: at the target the line comes down it, at the source it leaves by it.
    sti, sto = {}, {}
    for k in K:
        x = G.side_channel(k) - G.TB_MARGINS[1]
        for family_, name, turn in ((sti, "sti", 1), (sto, "sto", -1)):
            family_[k] = line(f"{name}{k}", hor(x + BEND, 0))
            bends[family_[k]] = [(x, 0, 1, turn, BEND)]
    cdl = {l: line(f"cdl{l}", vert(0, G.from_bottom(l) - BEND)) for l in LANES}
    mid = {t: line(f"mid{t}", vert(-t * G.ROW, 0)) for t in TOPS if t}
    cal = {l: line(f"cal{l}", vert(BEND - G.from_top(l), 0)) for l in LANES}
    marks, small_marks = [[font.colored(f"pm{n}{'s' * size}", c.parent_marks(form, lambda d, w: (w, -d), size))
                           for n, form in enumerate(c.note.parents)] for size in (0, 1)]
    ends, small_ends = c.cm(lambda d, w: (w, d))

    segments = [{0: low}, {0: lowj}, vi, vs, vsl, hzj, hzl, hzm, sti, sto, cdl, mid, cal]
    twin = dict(zip(every(segments), c.dash(every(segments))))
    both = lambda g: [g, twin[g]]
    c.bends.update({g: turns for piece, turns in bends.items() for g in both(piece)})

    # ---- the glyphs of each key -------------------------------------------
    lookup([rule([near, dd[0]], "lowq", low), rule([], "lowq", lowj)], [near, *dd.values(), "lowq", *all_far])
    combine({l: [lc[d][l] for d in RANKS] for l in LANES}, band, "viq", vi, lambda l, b: (b, l))
    lookup([rule([near, dd[v]], "hzq", g) for v, g in hzj.items()], [near, *all_far, *dd.values(), "hzq"])
    lookup([rule([all_far, X[m]], "hzq", g) for m, g in hzl.items()], [near, *all_far, *X.values(), "hzq"])
    Y = family("Y", TOPS)
    copy(Yd, "dyq", Y)
    copy(pu, "syq", Y)
    channels = family("Cx", K)
    for placeholder, glyphs in (("stkq", sti), ("stdq", sto), ("cxq", channels)):
        lookup([rule([ch[k], all_far], placeholder, glyphs[k]) for k in K],
               ch + all_far + [placeholder])
    lookup([rule([all_far, Yn[y]], "cyq", Y[y]) for y in TOPS], all_far + [near, *Yn.values(), "cyq"])
    lookup([rule([far[r][l]], "cdlq", cdl[l]) for r in RANKS for l in LANES], all_far + [near, "cdlq"])
    combine(gt, Yn, "midq", mid, lambda t, y: t - y, guard=[all_far], barrier=[near])
    lookup([rule([lc[d][l], all_far], "calq", cal[l]) for d in RANKS for l in LANES],
           all_lc + all_far + [near, "calq"])
    # The lane of the line's last turn: its own gap, or the one it leaves by.
    turn = {l: [lc[d][l] for d in RANKS] + [far[r][l] for r in RANKS] for l in LANES}
    combine(turn, {**{("g", g): vg[g] for g in VG}, **{("h", u): vh[u] for u in VH}}, "vsq",
            {**{("g", *k): g for k, g in vs.items()}, **{("h", *k): g for k, g in vsl.items()}},
            lambda l, v: (*v, l))
    lookup([rule([all_far, Sx[m]], "hzdq", g) for m, g in hzm.items()],
           all_far + [near, *Sx.values(), "hzdq"])
    lookup([f" sub pmq' {flag} by {marks[n]};" for n, flag in enumerate(c.parents.values(), 1)] +
           [f" sub pmq' by {marks[0]};"], ["pmq", *c.parents.values(), *ch])
    many = [pnv[n] for n in pnv if n >= G.CROWDED]
    lookup([rule([many], marks, small_marks)], [*pnv.values(), *marks])
    # A line that skips a rank needs the wider margin, for its channel.
    mgw = add("mgw", advance=G.TB_MARGINS[1], base=True)
    fea.lookup([f" sub mg' {cls(all_far)} by {mgw};"], see=all_far)

    # ---- labels, centred on the line --------------------------------------
    la = {(n, row): add(f"la{n}_{row}") for n in range(1, MAX_LABEL + 1) for row in range(2)}
    all_labels = cls(c.labels)
    # Longest first: the first rule that matches counts the whole label.
    lookup([f" sub {c.lbl}' {' '.join([all_labels] * n)} by {la[n, 0]};" for n in range(MAX_LABEL, 0, -1)],
           [c.lbl, c.slbl, *c.labels])  # a count stops at the next loop's label
    lookup([rule([lr[1]], [la[n, 0] for n in range(1, MAX_LABEL + 1)], [la[n, 1] for n in range(1, MAX_LABEL + 1)])],
           [*lr.values(), *la.values()])

    # ---- canvas width -----------------------------------------------------
    lookup([rule([widest[n]], c.stop[0], c.stop[n - 1]) for n in widest if n > 1], widest.values())

    # ---- positioning ------------------------------------------------------
    Oxw = family("Oxw", SLOTS)
    c.widen(list(Ox.values()), list(Oxw.values()))
    pos = [f" pos {g} <{s * G.SLOT[w] * G.UNIT} 0 0 0>;" for w, f in enumerate((Ox, Oxw)) for s, g in f.items() if s]
    pos += [f" pos {g} <{m * G.UNIT} 0 0 0>;" for f in (X, Sx) for m, g in f.items() if m]
    pos += [f" pos {g} <{G.side_channel(k) - G.TB_MARGINS[1]} 0 0 0>;" for k, g in channels.items()]
    fea.lookup(pos, into=fea.dist)
    anchors = [*X.values(), *Sx.values(), *channels.values()]
    fea.attach_values(Y, [(anchors, lambda y: (0, -y * G.ROW))])
    fea.attach_values(Oy, [([*Ox.values(), *Oxw.values()], lambda y: (0, -y * G.ROW))])
    rows = list(Y.values())
    fea.attach(both(low), [(rows, 0, 0)])
    fea.attach(both(lowj), [(rows, G.NUDGE, 0)])
    lows = both(low) + both(lowj)
    fea.attach([g for v in vi.values() for g in both(v)], [(lows, 0, G.LOW)])
    fea.attach(ends + small_ends, [(lows, 0, 0)])
    fea.attach([g for f in (hzj, hzl) for v in f.values() for g in both(v)],
               [(both(g), 0, G.rise(b, l)) for (b, l), g in vi.items()])
    fea.attach([g for f in (vs, vsl) for v in f.values() for g in both(v)], [(rows, 0, 0)])
    fea.attach([g for v in hzm.values() for g in both(v)],
               [(both(g), 0, -G.drop(v, l)) for (v, l), g in vs.items()] +
               [(both(g), 0, -G.leave(v, l)) for (v, l), g in vsl.items()])
    fea.attach([g for f in (sti, sto) for v in f.values() for g in both(v)],
               [(both(g), -m * G.UNIT - G.NUDGE, 0) for m, g in hzl.items()] +
               [(both(g), -m * G.UNIT, 0) for m, g in hzm.items()])
    for segment in (cdl, mid):
        fea.attach([g for v in segment.values() for g in both(v)], [(rows, 0, 0)])
    fea.attach([g for v in cal.values() for g in both(v)], [(both(g), 0, -t * G.ROW) for t, g in mid.items()])
    fea.attach(marks + small_marks, [(rows, 0, 0)])
    for (n, row), anchor in la.items():
        fea.attach([anchor], [(lows, -n * G.LABEL_CHAR // 2, G.label_y(row))])
    c.label_anchors.append((list(la.values()), 0, 0))
    c.line_ends = lows, marks + small_marks  # where a line meets its boxes
    return list(Oy.values())


def after_marks(c, ends, small_ends):
    """Once the child markers are chosen: small ones on a crowded edge."""
    many = [f"cnv{n}" for n in ROWS if n >= G.CROWDED]
    c.fea.lookup([c.fea.sub(c.fea.cls(many), ends, small_ends)], see=[f"cnv{n}" for n in ROWS] + ends)
