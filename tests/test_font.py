"""Shape schemas with native HarfBuzz and compare with an independent layout.

Run `uv run -m fontc.build` first, then `uv run pytest -q`.
"""
import itertools
import math
import random
import re
from dataclasses import replace
from pathlib import Path

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from fontc import geometry as G
from fontc.build import FONT, FONT_LR
from fontc.core import BEND
from fontc.jsdsl import compile_source, separate_ports
from fontc.schema import (EMPTY_ROW, PARENTS, CARDS, CLASSES, COLORS, LETTERS, MAX_COMMENT, MAX_FIELD_NAME, MAX_FIELDS, MAX_INCOMING, MAX_LABEL, MAX_REFS, MAX_TABLE_NAME,
                    MAX_TABLES, MAX_TYPE, TEXT_CHARS, THEME, VIETNAMESE, Field, SchemaError, label_limit,
                    Table, encode, parse)

EXAMPLE = (Path(__file__).parent.parent / "examples" / "ecommerce.erd").read_text().strip()


@pytest.fixture(scope="module", params=["tb", "lr"])
def font(request):
    path = FONT if request.param == "tb" else FONT_LR
    tt = TTFont(path)
    face = hb.Face(hb.Blob.from_file_path(str(path)))
    hbfont = hb.Font(face)
    hbfont.scale = (1000, 1000)  # positions in design units, as the geometry has them
    return hbfont, tt.getGlyphOrder(), tt["glyf"], request.param


def shape(font, text):
    """[(glyph name, x, y)] of every inked glyph, in paint order, plus advance."""
    hbfont, order, glyf = font[:3]
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    out, pen = [], 0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        name = order[info.codepoint]
        assert name != ".notdef", text
        if glyf[name].numberOfContours:
            out.append((name, pen + pos.x_offset, pos.y_offset))
        pen += pos.x_advance
    return out, pen


def is_self(field, i):
    """A relationship of table i with itself."""
    return field.is_link and field.ref[0] == i


def keys_of(table, i):
    """The relationships of table i with other tables."""
    return [f for f in table.fields if f.ref and f.ref[0] != i]


def height(table, i):
    """Rows of a table top to bottom: a relationship with another table and no field takes none."""
    return sum(not f.is_link or is_self(f, i) for f in table.fields)


def rows_lr(table, i):
    """Rows of a table left to right: the first such relationship takes none."""
    return len(table.fields) - any(f.is_link and not is_self(f, i) for f in table.fields)


def parent_mark(field):
    """The number of a key's referenced end in the names of its glyphs."""
    return list(PARENTS).index(field.parent)


def ranks_of(tables):
    ranks = []
    for i, table in enumerate(tables):
        ranks.append(max((ranks[f.ref[0]] + 1 for f in keys_of(table, i)), default=0))
    return ranks


def labelled(field, drawn, x, y):
    """The glyphs of one key: its lines (dashed if so), then its label from (x, y)."""
    if field.dashed:
        drawn = [(n if n.startswith(("cm", "pm")) else f"{n}d", dx, dy) for n, dx, dy in drawn]
    return drawn + [(f"lb{ord(c)}", x + n * G.LABEL_CHAR, y) for n, c in enumerate(field.label)]


def reference_lr(tables, wide):
    """Per table (x, row unit of its header), per key its glyphs, and the advance."""
    w = "w" * wide
    ranks, tops, filled = ranks_of(tables), [], {}
    for i, (rank, table) in enumerate(zip(ranks, tables)):
        tops.append(filled.get(rank, 0))
        filled[rank] = tops[-1] + rows_lr(table, i) + 2

    def wires(k, field, child, row):
        target, target_row = field.ref
        s, d = ranks[target], ranks[child]
        us, ud = tops[target] + target_row, tops[child] + row
        sx, sy = G.column_x(s, wide) + G.WIDTHS[wide], G.port_out(us)
        dx, dy = G.column_x(d, wide) - G.GUTTER, G.port_in(ud)
        diff = ud - us
        channel = G.channel(k)
        out = [(f"h2_{k}", dx, dy), (f"cm{list(CARDS).index(field.card)}", dx, dy)]
        if d - s > 1:
            out += [(f"ui{ud}", dx + channel, dy), (f"ri{k}", dx + channel, 0)]
        out.append((f"h1{parent_mark(field) or ''}_{k}", sx, sy))
        if d - s > 1:
            out += [(f"uo{us}", sx + channel, sy), (f"ro{k}", sx + channel, 0),
                    (f"hw{d - s}{w}", sx + channel, G.highway(k))]
        else:
            out.append((f"v{'m' if diff < 0 else ''}{abs(diff)}", sx + channel, sy))
        if field.dashed:  # the marker of a left-to-right key carries its stroke
            out = [(f"{n}d", x, y) for n, x, y in out]
        return out + [(f"lb{ord(c)}", dx + G.GUTTER - G.ZONE + n * G.LABEL_CHAR, dy)
                      for n, c in enumerate(field.label)]

    origins = [(G.column_x(r, wide), t) for r, t in zip(ranks, tops)]
    return origins, wires, G.advance(max(ranks), wide)


def reference_tb(tables, wide):
    ranks = ranks_of(tables)
    keys = [(i, f.ref[0]) for i, t in enumerate(tables) for f in keys_of(t, i)]  # (child, parent)
    for i in range(len(tables)):
        children = [ranks[child] for child, parent in keys if parent == i]
        if children and not keys_of(tables[i], i):
            ranks[i] = min(children) - 1
    across = [ranks.count(r) for r in range(max(ranks) + 1)]
    slots = [max(across) - across[r] + 2 * ranks[:i].count(r) for i, r in enumerate(ranks)]
    long = [ranks[child] - ranks[parent] > 1 for child, parent in keys]
    margin = G.TB_MARGINS[any(long)]
    bands, tops, y = [], [], 0
    for r in range(len(across)):
        lines = sum(ranks[c] == r for c, _ in keys) + sum(l and ranks[p] == r - 1 for l, (_, p) in zip(long, keys))
        bands.append(G.band(lines) if r else 0)
        tops.append(y + bands[r])
        y = tops[r] + max(height(t, i) for i, (t, rank) in enumerate(zip(tables, ranks)) if rank == r) + 1

    def wires(k, field, child, row):
        parent = field.ref[0]
        r, d = ranks[parent], ranks[child]
        out_of = [j for j, (_, p) in enumerate(keys) if p == parent]
        into = [j for j, (c, _) in enumerate(keys) if c == child]
        lane = sum(ranks[c] == d for c, _ in keys[:k])
        leaving = sum(long[j] and ranks[p] == r for j, (_, p) in enumerate(keys[:k]))
        x1 = margin + G.port_x(slots[parent], out_of.index(k), len(out_of), 0, wide)
        x2 = margin + G.port_x(slots[child], into.index(k), len(into), 1, wide)
        nudge = G.NUDGE if long[k] or x1 != x2 else 0
        end = x2 + nudge
        bottom = tops[r] + height(tables[parent], parent) + 1
        y1, y2 = -bottom * G.ROW, -tops[d] * G.ROW
        lane_y = y2 + bands[d] * G.ROW - G.from_top(lane)
        out = [("lowj" if nudge else "low", end, y2), (f"vi{bands[d]}_{lane}", end, y2 + G.LOW),
               (f"cm{list(CARDS).index(field.card)}{'s' * (len(into) >= G.CROWDED)}", end, y2)]
        if long[k]:
            gap = tops[r + 1]
            out += [(f"hzl{(x2 - margin) // G.UNIT}", end, lane_y), (f"sti{k}", margin, lane_y),
                    (f"cdl{leaving}", G.side_channel(k), -gap * G.ROW),
                    (f"mid{tops[d] - bands[d] - gap}", G.side_channel(k), -gap * G.ROW),
                    (f"cal{lane}", G.side_channel(k), -(tops[d] - bands[d]) * G.ROW)]
            down = gap - bottom
            low_y = y1 - G.leave(down, leaving)
            out += [(f"vsl{down}_{leaving}", x1, y1), (f"hzm{(x1 - margin) // G.UNIT}", x1, low_y),
                    (f"sto{k}", margin, low_y)]
        else:
            across = (x1 - x2) // G.UNIT  # 0: the piece that bridges the lane
            out.append((f"hzj{'m' if across < 0 else ''}{abs(across)}", end, lane_y))
            out.append((f"vs{tops[d] - bands[d] - bottom}_{lane}", x1, y1))
        out.append((f"pm{parent_mark(field)}{'s' * (len(out_of) >= G.CROWDED)}", x1, y1))
        label_x = end - len(field.label) * G.LABEL_CHAR // 2
        row_y = y2 + G.label_y(G.label_row(into.index(k), len(into), wide))
        return labelled(field, out, label_x, row_y)

    origins = [(margin + s * G.SLOT[wide] * G.UNIT, tops[r]) for s, r in zip(slots, ranks)]
    return origins, wires, margin + G.down_advance(max(across) - 1, wide)


def drawn_text(text, widths, x, y):
    """The glyphs of a text in the narrowest face its length needs."""
    width = next(width for longest, width in widths.items() if len(text) <= longest)
    face = "ch" if width == G.CHAR else f"c{width}_"
    return [(f"{face}{ord(c)}", x + n * width, y) for n, c in enumerate(text) if c != " "]


# The badge of a field that is a (primary, unique, foreign) key.
BADGES = {(True, False, False): "pk", (False, True, False): "uk", (False, False, True): "fk",
          (True, True, False): "pkuk", (True, False, True): "pkfk", (False, True, True): "fkuk",
          (True, True, True): "pkfkuk"}


def tiles(name, width):
    return [f"{name}{width}", f"{name}_1{width}", f"{name}_2{width}"]


def reference(direction, tables):
    wide = G.is_wide(tables, direction == "tb")
    w, width = "w" * wide, G.WIDTHS[wide]
    origins, wires, advance = (reference_tb if direction == "tb" else reference_lr)(tables, wide)
    out, k = [], 0
    for i, (table, (x, top)) in enumerate(zip(tables, origins)):
        y = -top * G.ROW
        color = table.color - 1 if table.color else CLASSES + i % len(THEME)
        out += [(name, x, y) for name in tiles(f"hdr{color}", w)]
        out += drawn_text(table.name, {MAX_TABLE_NAME: G.CHAR}, x + (width - len(table.name) * G.CHAR) // 2, y)
        above, links = "hdr", 0
        for row, field in enumerate(table.fields, 1):
            own = field.is_link and field.ref[0] == i
            key = field.is_link and not own
            links += key
            # Top to bottom, a relationship without a field takes no row. Left to
            # right, the first one arrives at the header, each further one at a
            # row without columns. One of the table with itself is such a row too.
            if key and (direction == "tb" or links == 1):
                row = 0
            elif key:
                row -= 1
            yr = y - row * G.ROW
            if row:
                if field.is_link:
                    above = "joined" if above in ("hdr", "joined") else "plain"
                    names = tiles(f"{above}{color}", w)
                else:
                    above = "row"
                    names = tiles(f"row_{color}", w)
                    if field.comment:
                        names[0] = f"rowc_{color}{w}"
                out += [(name, x, yr) for name in names]
            if field.name:
                marks = (field.pk, field.uk, field.fk)
                if any(marks):
                    badge = BADGES[field.pk, field.uk, field.fk or bool(field.ref)]
                    out.append(("fku" if marks == (False, False, True) else badge, x + G.KEY_X[wide], yr))
                up = G.RAISE if field.comment else 0
                out += drawn_text(field.name, G.NAME_WIDTHS, x + G.NAME_X[wide], yr + up)
                out += drawn_text(field.type, G.TYPE_WIDTHS, x + G.TYPE_X, yr + up)
                out += [(f"mc{ord(c)}", x + G.NAME_X[wide] + n * G.COMMENT_CHAR, yr)
                        for n, c in enumerate(field.comment) if c != " "]
                if field.ref and not any(marks):
                    out.append(("fk", x + G.KEY_X[wide], yr))
            if own:
                loop = f"loop{list(PARENTS).index(field.parent)}{list(CARDS).index(field.card)}"
                out.append((loop + "d" * field.dashed, x + (width if direction == "tb" else 0), yr - G.LOOP_DOWN))
                out += [(f"lb{ord(c)}", x + G.TYPE_X + n * G.LABEL_CHAR, yr - G.LOOP_DOWN)
                        for n, c in enumerate(field.label)]
            elif field.ref:
                out += wires(k, field, i, row)
                k += 1
    return out, advance


def contours(glyf, name, scale=1):
    coords, ends, _ = glyf[name].getCoordinates(glyf)
    start = 0
    for end in ends:
        xs, ys = zip(*coords[start:end + 1])
        yield tuple(round(v / scale) for v in (min(xs), min(ys), max(xs), max(ys)))
        start = end + 1


def joined_dashes(boxes):
    """Line boxes with the dashes of one stroke merged."""
    out = []
    flat = sorted((b for b in boxes if b[2] - b[0] >= b[3] - b[1]), key=lambda b: (b[1], b[3], b[0]))
    tall = sorted((b for b in boxes if b[2] - b[0] < b[3] - b[1]), key=lambda b: (b[0], b[2], b[1]))
    for group, along, across in ((flat, 0, 1), (tall, 1, 0)):
        for box in group:
            last = out[-1] if out else None
            if (last and last[across] == box[across] and last[across + 2] == box[across + 2]
                    and box[along] <= last[along + 2] + G.PERIOD - G.DASH):
                merged = list(last)
                merged[along + 2] = max(last[along + 2], box[along + 2])
                out[-1] = tuple(merged)
            else:
                out.append(box)
    return out


KEY_START = re.compile(r"low(j)?d?|h2_\d+d?")
KNEE = re.compile(r"kn_[ab]([lr])([du])(\d+)")
# Line pieces by the way they run; `hzj0` bridges a lane, so it runs down.
UPRIGHT = re.compile(r"(v[ism0-9]|uo|ui|ro\d|ri\d|low|cdl|mid|cal|hzj0)")
FLAT = re.compile(r"(h1|h2_|hz(?!j0)|st[io]|hw|cm|tip_)")


def without_knees(shaped):
    return [g for g in shaped if not KNEE.fullmatch(g[0])]


def check_joints(glyf, keys, boxes, width, scale=1):
    """The lines of each key, a list of (glyph, x, y), join without a step, a gap
    or an overshoot, and turn only in rounded corners.

    A renderer may snap each glyph's origin to a pixel, so two pieces of one
    stretch stay in line only if both have their origin on it: every piece must.
    Exact to the font unit.
    """
    low = round(math.floor(-(width // 2) * scale + 0.5) / scale)  # as `Font.units` rounds
    near = width // 2 + 2
    for key in keys:
        strokes, knees = [], []  # (flat, line, start, end)
        for name, x, y in key:
            found = KNEE.fullmatch(name)
            if found:
                knees.append((x, y, 1 if found[1] == "r" else -1, 1 if found[2] == "u" else -1, int(found[3])))
                continue
            flat = not UPRIGHT.match(name)
            if flat and not FLAT.match(name):
                continue
            for x0, y0, x1, y1 in joined_dashes(list(contours(glyf, name, scale))):
                thick, long = (y1 - y0, x1 - x0) if flat else (x1 - x0, y1 - y0)
                if thick != width or (name.startswith("cm") and long <= max(2 * max(G.BAR), 135)):
                    continue  # part of a marker
                across = (y0, y1) if flat else (x0, x1)
                assert across == (low, low + width), ("piece off its origin's line", name, across)
                along = (x + x0, x + x1) if flat else (y + y0, y + y1)
                strokes.append((flat, y if flat else x, *along))
        for x, y, sx, sy, radius in knees:
            for flat, line, corner, tangent, way in ((True, y, x, x + sx * BEND, sx), (False, x, y, y + sy * radius, sy)):
                mine = [(a, b) for f, at, a, b in strokes if f == flat and at == line]
                assert any(a - near <= tangent <= b + near for a, b in mine), ("corner without its line", x, y, flat)
                for a, b in mine:
                    reach = (a if way > 0 else b) - corner
                    crosses = (b - corner) * way > 0
                    assert not (crosses and reach * way < (tangent - corner) * way - near), ("overshoot", x, y, a, b)
        for flat, line, a, b in strokes:
            for other, at, c, d in strokes:
                assert not (flat and not other and a < at + width // 2 and at - width // 2 < b
                            and c < line + width // 2 and line - width // 2 < d), ("sharp turn", line, at)
        runs = []  # the straight stretches: pieces of one line that touch
        for flat, line, a, b in sorted(strokes):
            if runs and runs[-1][:2] == [flat, line] and a <= runs[-1][3]:
                runs[-1][3] = max(runs[-1][3], b)
            else:
                runs.append([flat, line, a, b])
        for flat, line, a, b in runs:
            for end in (a, b):
                px, py = (end, line) if flat else (line, end)
                turns = any((y if flat else x) == line
                            and abs(end - (x + sx * BEND if flat else y + sy * radius)) <= near
                            for x, y, sx, sy, radius in knees)
                assert turns or any(x0 - near <= px <= x1 + near and y0 - near <= py <= y1 + near
                                    for x0, y0, x1, y1 in boxes), ("loose end", flat, line, end)


def check_routing(font, tables, shaped):
    """Geometry read back from the font: no wire enters a table, and no two
    wires run along each other unless they leave the same primary key, and the
    wires of each key join up from its source table to its target table. A label
    sits on its own line and touches no table, label or other key's line. Neither
    a label nor a marker touches another key's marker."""
    glyf = font[2]
    boxes = [(x, y - G.ROW, x + G.WIDTHS[n.endswith("w")], y) for n, x, y in shaped if n.startswith(("hdr", "row", "plain", "joined"))]
    sources = iter([f.ref for i, t in enumerate(tables) for f in keys_of(t, i)])
    segments, source, paths, labels, markers, keys = [], None, [], [], [], []
    loops, own, looped = [], [], False  # loops, and the labels in their rows
    for name, x, y in shaped:
        if name.startswith("loop"):
            x0, y0, x1, y1 = zip(*contours(glyf, name.removesuffix("d"), G.SCALE))
            loops.append((x + min(x0), y + min(y0), x + max(x1), y + max(y1)))
            own.append([])
            looped = True
            continue
        if looped and name.startswith("lb"):
            x0, y0, x1, y1 = next(contours(glyf, name, G.SCALE))
            own[-1].append((x + x0, y + y0, x + x1, y + y1))
            continue
        looped = False
        if KEY_START.fullmatch(name):  # the first glyph of each key's lines
            source = next(sources)
            keys.append([])
            paths.append([])
            labels.append([])
            markers.append((source, []))
        if name.startswith("lb"):
            x0, y0, x1, y1 = next(contours(glyf, name, G.SCALE))
            labels[-1].append((x + x0, y + y0, x + x1, y + y1))
        if not (FLAT.match(name) or UPRIGHT.match(name) or name.startswith(("pm", "kn_"))):
            continue
        keys[-1].append((name, x, y))
        if KNEE.fullmatch(name):
            x0, y0, x1, y1 = next(contours(glyf, name, G.SCALE))
            paths[-1].append((x + x0, y + y0, x + x1, y + y1))
            continue
        strokes = []
        for x0, y0, x1, y1 in contours(glyf, name, G.SCALE):
            w, h = x1 - x0, y1 - y0
            if min(w, h) > G.LINE:
                continue  # crow's foot and circle strokes
            strokes.append((x + x0, y + y0, x + x1, y + y1))
        if name.startswith(("h1", "cm", "pm")):
            # Bars, prongs and circles: longer than a dash, shorter than a line.
            # A dashed twin cuts its marker into dashes: take the solid outline.
            markers[-1][1].extend(
                (x + x0, y + y0, x + x1, y + y1) for x0, y0, x1, y1 in contours(glyf, name.removesuffix("d"), G.SCALE)
                if 2 * min(G.RADIUS) <= max(x1 - x0, y1 - y0) <= max(2 * max(G.BAR), 135))
        for box in joined_dashes(strokes):
            paths[-1].append(box)
            for bx0, by0, bx1, by1 in boxes:
                # Wire ends overlap a table edge by half a line width.
                assert not (box[0] < bx1 - G.LINE and box[2] > bx0 + G.LINE
                            and box[1] < by1 - G.LINE and box[3] > by0 + G.LINE), (name, box)
            w, h = box[2] - box[0], box[3] - box[1]
            if max(w, h) > 2 * max(G.BAR) + G.LINE:  # skip marker bars
                segments.append((w > h, box, source))
    check_joints(glyf, keys, boxes, G.LINE, G.SCALE)
    check_loops(boxes, loops, own, [box for path in paths for box in path],
                [box for chars in labels for box in chars] + [box for _, marks in markers for box in marks])
    check_labels(boxes, paths, labels)
    check_markers(markers, labels)
    for i, (flat, a, sa) in enumerate(segments):
        for other, b, sb in segments[i + 1:]:
            if flat != other or sa == sb:
                continue
            along = (0, 2) if flat else (1, 3)
            across = (1, 3) if flat else (0, 2)
            touching = a[across[0]] <= b[across[1]] and b[across[0]] <= a[across[1]]
            shared = min(a[along[1]], b[along[1]]) - max(a[along[0]], b[along[0]])
            assert not (touching and shared > G.LINE), (a, sa, b, sb)
    for path in paths:
        joined, loose = path[:1], path[1:]
        for box in joined:
            touching = [o for o in loose
                        if box[0] <= o[2] and o[0] <= box[2] and box[1] <= o[3] and o[1] <= box[3]]
            joined += touching
            loose = [o for o in loose if o not in touching]
        assert not loose, (path, loose)
    return paths


def check_loops(tables, loops, texts, lines, ink):
    """A loop stands on the edge of its row, clear of every table, line, label,
    marker and other loop; its label stays inside its table."""
    for n, (loop, text) in enumerate(zip(loops, texts, strict=True)):
        inside = loop[0] + G.LINE, loop[1], loop[2] - G.LINE, loop[3]
        assert not any(overlap(inside, box) for box in tables), ("loop on a table", n)
        assert not any(overlap(loop, box) for box in lines + ink + loops[n + 1:]), ("loop crossed", n)
        for char in text:
            assert any(box[0] < char[0] and char[2] < box[2] and box[1] <= char[1] + G.LINE and char[3] <= box[3] + G.LINE
                       for box in tables), ("loop label outside its table", n, char)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def check_labels(tables, paths, labels):
    spans = []
    for k, chars in enumerate(labels):
        if not chars:
            continue
        xs0, ys0, xs1, ys1 = zip(*chars)
        span = min(xs0), min(ys0), max(xs1), max(ys1)
        assert any(overlap(span, line) for line in paths[k]), ("label off its line", k)
        assert not any(overlap(span, box) for box in tables), ("label on a table", k)
        assert not any(overlap(span, other) for other in spans), ("labels collide", k)
        for j, path in enumerate(paths):
            assert j == k or not any(overlap(span, line) for line in path), ("label on a line", k, j)
        spans.append(span)


def check_markers(markers, labels):
    """Keys of one source may draw one marker in one place; nothing else of two
    keys may share ink."""
    for k, (source, marks) in enumerate(markers):
        assert marks, ("no marker", k)
        for j, (other, theirs) in enumerate(markers):
            if j == k:
                continue
            shared = source == other
            assert not any(overlap(a, b) and not (shared and a in theirs and b in marks)
                           for a in marks for b in theirs), ("markers overlap", k, j)
            assert not any(overlap(a, b) for a in marks for b in labels[j]), ("marker on a label", k, j)


def check(font, tables):
    if font[3] == "lr":  # as the compiler does: one marker form leaves a row
        tables = separate_ports(tables)
    text = encode(tables)
    assert parse(text) == tables
    shaped, width = shape(font, text)
    expected, expected_width = reference(font[3], tables)
    assert without_knees(shaped) == expected, text
    assert width == expected_width
    check_routing(font, tables, shaped)


def table(*fields, name="t"):
    return Table(name, tuple(fields))


ID = Field("id", "uuid", pk=True)


def fk(target, row=1, pk=False, **relationship):
    return Field("ref_id", "uuid", pk=pk, ref=(target, row), **relationship)


def test_example(font):
    tables = parse(EXAMPLE)
    assert [len(t.fields) for t in tables] == [3, 4, 3, 4, 4]
    check(font, tables)


def test_top_down_example_has_no_crossing(font):
    if font[3] != "tb":
        pytest.skip("top-down only")
    text = compile_source((Path(__file__).parent.parent / "examples" / "ecommerce.mmd").read_text())
    paths = check_routing(font, parse(text), shape(font, text)[0])
    across = [(k, b) for k, path in enumerate(paths) for b in path if b[2] - b[0] > 60]
    down = [(k, b) for k, path in enumerate(paths) for b in path if b[3] - b[1] > 60]
    assert not [(a, b) for j, a in across for k, b in down
                if j != k and a[0] < b[0] and b[2] < a[2] and b[1] < a[1] and a[3] < b[3]]


def test_field_edits_change_text_and_height(font):
    tables = parse(EXAMPLE)
    a = tables[0]
    tables[0] = Table(a.name, a.fields + (Field("joined at", "timestamptz(3)"),))
    check(font, tables)


def test_table_colors(font):
    check(font, [Table("a", (ID,), CLASSES), Table("b", (ID, fk(0)), 1), Table("c", (ID, fk(1))),
                 Table("d", (ID,), COLORS)])


# Either side of everything that makes a diagram wide.
@pytest.mark.parametrize("over", [0, 1])
@pytest.mark.parametrize("make", [
    lambda n: [table(Field("n" * (G.NARROW_NAME + n), "t", True))],
    lambda n: [table(Field("n", "t" * (G.NARROW_TYPE + n), True))],
    lambda n: [table(ID, name="N" * (G.NARROW_TITLE + n))],
    lambda n: [table(ID), table(*[fk(0, label="x" * 9)] * (G.NARROW_KEYS + n))],
    lambda n: [table(ID)] + [table(fk(0)) for _ in range(G.NARROW_INCOMING + n)],
], ids=["name", "type", "title", "keys", "incoming"])
def test_tables_widen_only_past_the_narrow_columns(font, make, over):
    tables = make(over)
    assert G.is_wide(tables) == over
    check(font, tables)


def test_two_keys_between_one_pair(font):
    check(font, [table(ID), table(ID, fk(0), fk(0))])


def test_shared_key_and_composite_primary_key(font):
    check(font, [table(ID), table(ID), table(fk(0, pk=True), fk(1, pk=True))])


def test_every_marker_dashed_line_and_label(font):
    label = "l" * MAX_LABEL
    keys = [fk(n % 2, card=card, parent=parent, dashed=dashed, label=label)
            for n, (card, parent, dashed) in enumerate(itertools.product(CARDS, PARENTS, (False, True)))]
    check(font, [table(ID), table(ID)] + [table(*keys[i:i + 4]) for i in range(0, len(keys), 4)])
    # One shared key with two parent markers, on rows that are also keys.
    check(font, [table(ID), table(fk(0, pk=True, label="a b", dashed=True)),
                 table(fk(1, pk=True, parent="o|", label="(x)"), fk(0, parent="o|", card="||"))])


def link(target, row=0, **relationship):
    """A relationship that belongs to no field."""
    return Field("", "", ref=(target, row), **relationship)


@pytest.mark.parametrize("marks", [m for m in itertools.product((False, True), repeat=3) if any(m)])
def test_every_key_badge(font, marks):
    pk, uk, fk_ = marks
    fields = [Field("a", "int", pk, uk=uk, fk=fk_)]
    if fk_:  # the same badge when the FK comes from a relationship
        fields.append(Field("b", "int", pk, ref=(0, 1), uk=uk))
    check(font, [table(ID), table(*fields)])


def test_tables_without_fields_and_relationships_without_a_field(font):
    """Header-only tables, many-to-many ends, and both row-0 forms of a key."""
    bare = table(name="bare")
    check(font, [bare])
    check(font, [bare, table(link(0, parent="o{", label="has"), name="other")])
    check(font, [table(ID, Field("b", "int", True)), table(fk(0, row=0), link(0, label="also")),
                 table(link(1, parent="|{", card="|{", dashed=True)), bare,
                 table(link(3), link(2), link(0))])


def test_disconnected(font):
    check(font, [table(ID) for _ in range(MAX_TABLES)])


def test_longest_chain_and_longest_span(font):
    chain = [table(ID)] + [table(ID, fk(i)) for i in range(MAX_TABLES - 1)]
    chain[-1] = table(ID, fk(MAX_TABLES - 2), fk(0))
    check(font, chain)


def words(n, alphabet=VIETNAMESE):
    return "".join((alphabet * n)[:n])


def test_longest_text_in_every_cell(font):
    """16 tables of 12 fields, every name and type at its limit, all Vietnamese."""
    assert len(VIETNAMESE) == 134
    full = Field(words(MAX_FIELD_NAME), words(MAX_TYPE, VIETNAMESE[40:]))
    check(font, [Table(words(MAX_TABLE_NAME), (ID,) + (full,) * (MAX_FIELDS - 1)) for _ in range(MAX_TABLES)])


@pytest.mark.parametrize("length", [1, 14, 15, 18, 19, 24, 25, MAX_TYPE, MAX_FIELD_NAME])
def test_long_names_and_types_are_condensed_to_fit(font, length):
    tables = [table(Field("n" * length, "t" * min(length, MAX_TYPE), pk=True), name="N" * length)]
    check(font, tables)
    # Nothing of a cell reaches its neighbour or leaves the table.
    shaped, _ = shape(font, encode(tables))
    glyf, wide = font[2], G.is_wide(tables)
    left = next(x for n, x, _ in shaped if n.startswith("hdr"))
    # The cell text of the first row: everything there but its tiles and badge.
    ink = [(x + x0 - left, x + x1 - left) for n, x, y in shaped
           if y == -G.ROW and not n.startswith(("row_", "pk"))
           for x0, _, x1, _ in contours(glyf, n, G.SCALE)]
    assert max(x1 for x0, x1 in ink if x0 < G.NAME_X[wide] - G.DIVIDE) < G.NAME_X[wide] - G.DIVIDE
    assert max(x1 for x0, x1 in ink if x0 >= G.NAME_X[wide] - G.DIVIDE) < G.KEY_X[wide] - G.DIVIDE


def labelled_keys(n, target=0):
    return [fk(target, label="l" * label_limit(n)) for _ in range(n)]


@pytest.mark.parametrize("keys", range(1, MAX_FIELDS + 1))
def test_longest_label_for_each_number_of_keys(font, keys):
    check(font, [table(ID), table(*labelled_keys(keys))])


def test_every_key_in_use(font):
    # The most keys into one table, from the most keys out of one table.
    fan = [table(ID), table(*labelled_keys(MAX_FIELDS)), table(*labelled_keys(MAX_INCOMING - MAX_FIELDS)),
           table(ID), table(*labelled_keys(MAX_REFS - MAX_INCOMING, target=3))]
    assert sum(f.ref is not None for t in fan for f in t.fields) == MAX_REFS
    check(font, fan)
    # Every key into one rank: the widest gap.
    check(font, [table(ID), table(ID)] + [table(*labelled_keys(8, target=i % 2)) for i in range(4)])
    # Every table below the first also skips up to it: the most side channels.
    chain = [table(ID), table(ID, fk(0))]
    chain += [table(ID, fk(i - 1), fk(0), *([fk(i - 2)] if i > 2 else [])) for i in range(2, 11)]
    used = sum(f.ref is not None for t in chain for f in t.fields)
    chain[-1] = table(*chain[-1].fields, *[fk(5)] * (MAX_REFS - used))
    check(font, chain)


def test_tallest_and_widest(font):
    full = Field("f" * 18, "t" * 14)
    # A chain of full tables: the deepest diagram.
    check(font, [table(ID, *[full] * 11)] +
          [table(ID, fk(i, label="x"), fk(i), *[full] * 9) for i in range(MAX_TABLES - 1)])
    # One table under all others: the widest rank.
    check(font, [table(ID)] + [table(ID, *[full] * 10, fk(0)) for _ in range(MAX_TABLES - 1)])


def random_tables(rng):
    """Any legal schema; half of them small enough for narrow tables."""
    tables, refs, incoming = [], 0, {}
    narrow = rng.random() < 0.5
    name, kind, title = ((G.NARROW_NAME, G.NARROW_TYPE, G.NARROW_TITLE) if narrow
                         else (MAX_FIELD_NAME, MAX_TYPE, MAX_TABLE_NAME))
    word = lambda limit: "".join(rng.choice(TEXT_CHARS) for _ in range(rng.randint(1, limit)))
    for i in range(rng.randint(1, MAX_TABLES)):
        fields = []
        named = rng.randint(0, MAX_FIELDS)
        links = rng.randint(1, 3) if i and rng.random() < 0.3 else 0
        for row in range(min(named + links, MAX_FIELDS)):
            unbound = row >= named
            keys = [(t, r) for t, other in enumerate(tables)
                    for r in [0, *(r for r, f in enumerate(other.fields, 1) if (f.pk or f == EMPTY_ROW) and not unbound)]
                    if incoming.get(t, 0) < MAX_INCOMING]
            ref, relationship = None, {}
            used = sum(f.ref is not None for f in fields)
            if keys and refs < MAX_REFS and (unbound or rng.random() < 0.35) and not (narrow and used >= G.NARROW_KEYS):
                ref, refs = rng.choice(keys), refs + 1
                incoming[ref[0]] = incoming.get(ref[0], 0) + 1
                relationship = dict(card=rng.choice(list(CARDS)), dashed=rng.random() < 0.3,
                                    parent=rng.choice(list(PARENTS)) if rng.random() < 0.4 else "||")
            if unbound:
                if ref:
                    fields.append(Field("", "", ref=ref, **relationship))
                continue
            if ref is None and rng.random() < 0.05:
                fields.append(EMPTY_ROW)
                continue
            fields.append(Field(word(name), word(kind), rng.random() < (0.9 if row == 0 else 0.15), ref,
                                uk=rng.random() < 0.1, fk=ref is None and rng.random() < 0.1,
                                comment=word(G.NARROW_COMMENT if narrow else MAX_COMMENT)
                                if rng.random() < 0.2 else "", **relationship))
        limit = label_limit(sum(f.ref is not None for f in fields))
        fields = [replace(f, label=word(limit)) if f.ref and rng.random() < 0.7 else f for f in fields]
        if rng.random() < 0.3:  # relationships with itself, before those without a field
            own = [Field("", "", ref=(i, 0), card=rng.choice(list(CARDS)), parent=rng.choice(list(PARENTS)),
                         dashed=rng.random() < 0.3, label=word(MAX_LABEL) if rng.random() < 0.7 else "")
                   for _ in range(rng.randint(1, 3))]
            at = next((n for n, f in enumerate(fields) if f.is_link), len(fields))
            fields[at:at] = own[:MAX_FIELDS - len(fields)]
        color = rng.randint(1, COLORS) if rng.random() < 0.3 else None
        tables.append(Table(word(title), tuple(fields), color))
    return tables


def test_self_relationships(font):
    """Every pair of markers, solid and dashed, as loops on one table; loops in
    two ranks, with fields, and beside lines into and out of the table."""
    loop = lambda i, **kwargs: Field("", "", ref=(i, 0), **kwargs)
    for dashed in (False, True):
        pairs = list(itertools.product(PARENTS, CARDS))
        for start in range(0, len(pairs), 8):
            loops = [loop(0, parent=p, card=c, dashed=dashed, label="l" * MAX_LABEL) for p, c in pairs[start:start + 8]]
            check(font, [table(ID, Field("f" * 18, "t" * 14), *loops)])
    check(font, [table(ID, loop(0)), table(loop(1, label="mine"), link(0, label="has")),
                 table(ID, fk(0), loop(2), link(1), link(0))])


def test_random(font):
    rng = random.Random(7)
    for _ in range(200):
        check_fitting(font, random_tables(rng))


def check_fitting(font, tables):
    """Check a schema, unless left to right its added port rows overfill a table."""
    if font[3] == "tb" or all(len(t.fields) <= MAX_FIELDS for t in separate_ports(tables)):
        check(font, tables)


def dense_tables(rng):
    """A few referenced tables and many long labels into neighbouring tables."""
    parents = [table(ID, name=f"p{n}") for n in range(rng.randint(1, 3))]
    children = []
    for n in range(rng.randint(2, min(6, MAX_TABLES - len(parents)))):
        count = rng.randint(1, min(8, MAX_REFS // 6))
        children.append(table(*[
            link(rng.randrange(len(parents)), parent=rng.choice(list(PARENTS)), card=rng.choice(list(CARDS)),
                 dashed=rng.random() < 0.2,
                 label=rng.choice("mWễốB") * rng.choice([label_limit(count), rng.randint(1, label_limit(count))]))
            for _ in range(count)], name=f"c{n}"))
    tables = [*parents, *children]
    incoming = [sum(f.ref[0] == p for t in children for f in t.fields) for p in range(len(parents))]
    return tables if max(incoming) <= MAX_INCOMING and sum(incoming) <= MAX_REFS else dense_tables(rng)


def test_dense_labels_and_markers_stay_apart(font):
    rng = random.Random(44)
    for _ in range(400):
        check_fitting(font, dense_tables(rng))


# Both once drew different markers, or two labels, on top of each other.
REVIEWED = {
    "markers from one header": """erDiagram
      root ||--o{ a : owns
      root |o..o{ b : licenses
      root }o--o{ c : associates
      root }|--o{ d : supplies""",
    "markers from one key": """erDiagram
      warehouses {
        uuid id PK
      }
      shipments {
        uuid origin_id FK
        uuid destination_id FK
      }
      warehouses ||--o{ shipments : origin_id
      warehouses |o..o{ shipments : destination_id""",
    "labels over neighbouring tables": "\n".join(["erDiagram"] + [
        f"p{p} ||--o{{ {child} : {label}" for p, child, label in [
            (0, "c0", "ốố"), (0, "c0", "BB"), (1, "c0", "m" * 7), (1, "c0", "B" * 7), (1, "c0", "ễ" * 14),
            (0, "c2", "W" * 15), (1, "c2", "m" * 15), (1, "c2", "BB"), (0, "c2", "W" * 7), (1, "c2", "ễ" * 14),
            (0, "c3", "ố" * 14), (0, "c3", "ố" * 15)]]),
}


@pytest.mark.parametrize("source", REVIEWED.values(), ids=REVIEWED)
def test_reviewed_overlaps(font, source):
    check(font, parse(compile_source(source)))


def test_one_row_sends_one_marker_form(font):
    keys = [link(0, parent=form) for form in ("o|", "||", "o{", "|{", "o|")]
    tables = separate_ports([table(ID), table(*keys)])
    # The header goes to `||`; each further form adds a row, and equal forms share.
    assert [f.ref[1] for f in tables[1].fields] == ([2, 0, 3, 4, 2])
    assert tables[0].fields == (ID, EMPTY_ROW, EMPTY_ROW, EMPTY_ROW)
    check(font, tables)


def schema_of(*tables):
    """A schema string of tables given as their cells, past what `encode` allows."""
    return "".join(f"{LETTERS[i]}[t|{cells}]" for i, cells in enumerate(tables)) + ";"


@pytest.mark.parametrize("text, message", [
    ("A[t|id:uuid]", "end with"),
    ("B[t|*id:uuid];", "expected table"),
    ("A9[t|*id:uuid];", "expected table"),
    ("Am[t|*id:uuid];", "expected table"),
    (schema_of("*id:uuid", ">A0|x:int"), "fields come before"),
    (schema_of("*id:uuid", "^x:int>A1"), "without a relationship"),
    (schema_of("*id:uuid", ">A2"), "missing row"),
    (schema_of("*id:uuid", "*>A0"), "bad field"),
    (schema_of("*id:uuid|x:int>A1"), "earlier table"),
    (schema_of("*id:uuid|n:int", "x:int>A2"), "non-PK"),
    (schema_of("*id:uuid", "x:int>A2"), "missing row"),
    (schema_of("*id:uuid", "x:int>A13"), "bad field"),
    (schema_of("*id:uuid|é₫:int"), "unsupported characters"),
    (schema_of("*id:uuid|ta\u0300i:int"), "unsupported characters"),  # not NFC
    (schema_of("*id:uuid", "x:int>A1="), "empty relationship label"),
    (schema_of("*id:uuid", "x:int>A1!&"), "bad field"),
    (schema_of("*id:uuid", "x:int>A1=" + "l" * (MAX_LABEL + 1)), "relationship label"),
    (schema_of("*id:uuid", "|".join(["x:int>A1=" + "l" * 11] + ["x:int>A1"] * 6)), "at most 10"),
    (schema_of("*id:uuid", "|".join(["x:int>A1=abc"] + ["x:int>A1"] * 11)), "at most 2"),
    ("A[" + "n" * (MAX_TABLE_NAME + 1) + "|*id:uuid];", "table name"),
    (schema_of("n" * (MAX_FIELD_NAME + 1) + ":int"), "field name"),
    (schema_of("x:" + "t" * (MAX_TYPE + 1)), "field type"),
    (schema_of("|".join(["x:int"] * (MAX_FIELDS + 1))), "fields"),
    (schema_of(*["x:int"] * MAX_TABLES) [:-1] + "Q[t|x:int];", "expected table"),
    (schema_of("*id:uuid", *["|".join(["x:int>A1"] * MAX_FIELDS)] * 2), "may reference"),
    (schema_of("*id:uuid", "*id:uuid", *["|".join([f"x:int>{t}1"] * 11) for t in "ABA"]), "foreign keys"),
])
def test_validator_rejects(text, message):
    with pytest.raises(SchemaError, match=message):
        parse(text)
