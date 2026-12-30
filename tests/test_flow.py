"""Shape flowcharts with native HarfBuzz and compare with an independent layout.

The reference draws every edge as a polyline of its own; the ink of the font
must cover those lines and nothing else. Run `uv run -m fontc.build` first, then
`uv run pytest -q`.
"""
import random
import re
from dataclasses import replace
from pathlib import Path

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from fontc import flow_geometry as G
from fontc.core import BEND, LINE
from fontc.flow_build import FONTS
from fontc.flow_schema import (CROWDED, MARKERS, MAX_CROWDED_LABEL, MAX_EDGE_LABEL, MAX_EDGES, MAX_INCOMING, MAX_LINE,
                         MAX_NODES, SHAPES, STYLES, TEXT_CHARS, Edge, FlowError, Node, edges_of, encode, incoming,
                         parse, with_ports)
from fontc.jsdsl import padded_flow
from fontc.schema import CLASSES
from test_font import contours, shape

EXAMPLE = (Path(__file__).parent.parent / "examples" / "checkout.flow").read_text().strip()


@pytest.fixture(scope="module", params=G.DIRECTIONS)
def font(request):
    path = FONTS[request.param]
    face = hb.Face(hb.Blob.from_file_path(str(path)))
    tt = TTFont(path)
    return hb.Font(face), tt.getGlyphOrder(), tt["glyf"], request.param, tt["head"].unitsPerEm / 1000


def ranks_of(nodes):
    ranks = []
    for node in nodes:
        ranks.append(max((ranks[e.node] + 1 for e in node.edges), default=0))
    return ranks


def reference(direction, nodes):
    """The chart as the font should draw it: its frame, node centres, edges (dicts
    with source, target, edge, polyline, marker origins, label centre) and advance."""
    ranks = ranks_of(nodes)
    count = [ranks.count(r) for r in range(G.RANKS)]
    widest, top = max(count), max(ranks)
    slots = [widest - count[r] + 2 * ranks[:i].count(r) for i, r in enumerate(ranks)]
    frame = G.Frame(direction, max(G.wide_class(n.shape, G.bucket(n.label)) for n in nodes))
    edges = list(edges_of(nodes))
    long = [(a, d) for a, d, *_ in edges if ranks[d] - ranks[a] != 1]
    into = [sum(ranks[d] == r for _, d, *_ in edges) for r in range(G.RANKS)]
    leaving = [sum(ranks[a] == r for a, _ in long) for r in range(G.RANKS)]
    cum = [frame.lanes_before(into[0])]
    for r in range(1, G.RANKS):
        cum.append(cum[-1] + into[r] + leaving[r - 1])
    total = cum[-1] + leaving[-1]
    centre = [(frame.centre(r, cum[r]), frame.across(s)) for r, s in zip(ranks, slots)]

    counts = incoming(nodes)
    lanes, leaves, channel, drawn = {}, {}, 0, []
    for a, d, edge, back in edges:
        span, lane = ranks[d] - ranks[a], lanes.get(ranks[d], 0)
        lanes[ranks[d]] = lane + 1
        straight = counts[d] == 1 and span == 1 and slots[a] == slots[d] and not edge.tail
        offset = 0 if straight else frame.ports[counts[d]][edge.port]
        stem = frame.stem if edge.tail else 0
        (ua, va), (ud, vd), half = centre[a], centre[d], frame.column // 2
        leave_at = frame.reach(nodes[a].shape, G.bucket(nodes[a].label), stem, far=True)
        # A small node takes every line at its middle: they turn there from their ports.
        point = nodes[d].shape in G.POINTS
        enter_at = frame.reach(nodes[d].shape, G.bucket(nodes[d].label), 0 if point else offset)
        start, end = ua + leave_at, ud - enter_at
        turn = ud - half - frame.tail - lane * G.LANE
        va += stem
        if span != 1:
            leave = leaves.get(ranks[a], 0)
            leaves[ranks[a]] = leave + 1
            first = ua + half + G.HEAD + leave * G.LANE
            side = frame.channel(channel)
            channel += 1
            line = [(start, va), (first, va), (first, side), (turn, side), (turn, vd + offset), (end, vd + offset)]
        elif straight:
            line = [(start, va), (end, vd)]
        else:
            line = [(start, va), (turn, va), (turn, vd + offset), (end, vd + offset)]
        aim = vd + offset
        if point and offset:
            bus = end - G.ARROW - min(BEND, abs(offset) // 2) - 8
            line[-1:] = [(bus, aim), (bus, vd), (end, vd)]
            aim = vd
        label = None
        if edge.label:
            if frame.down:
                label = (ud - half - 60 - (0 if straight else edge.port % 2) * 100, vd + offset)
            else:
                width = len(edge.label) * G.SMALL_CHAR + 2 * G.LABEL_PAD
                stagger = edge.port % 2 * 200 if counts[d] > CROWDED else 0
                label = (ud - half - 30 - width // 2 - stagger, vd + offset)
        drawn.append({"source": a, "target": d, "edge": edge, "line": line, "label": label,
                      "tail": (start, va), "head": (end - G.ARROW, aim)})

    if frame.down:
        origin = G.MARGIN + len(long) * G.LANE
        advance = origin + 2 * widest * frame.half_pitch + G.MARGIN
    else:
        advance = frame.length(top, total)
        origin = advance if direction == "RL" else 0

    def at(u, v):
        x, y = frame.xy(u, v)
        return x + origin, y

    return frame, at, centre, drawn, advance


def node_box(frame, at, centre, node):
    """(x0, y0, x1, y1) of a node."""
    along, across = frame.box(node.shape, G.bucket(node.label))
    (ax, ay), (bx, by) = at(centre[0] - along, centre[1] - across), at(centre[0] + along, centre[1] + across)
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def inside(box, x, y, margin=0):
    return box[0] - margin <= x <= box[2] + margin and box[1] - margin <= y <= box[3] + margin


def segment_box(a, b, grow=LINE / 2):
    return (min(a[0], b[0]) - grow, min(a[1], b[1]) - grow, max(a[0], b[0]) + grow, max(a[1], b[1]) + grow)


def along(a, b, step=6):
    n = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) // step))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def style_of(name):
    """The line style of a piece glyph, by its suffix."""
    return "dotted" if re.search(r"(\d|none)d$", name) else "thick" if re.search(r"(\d|none)t$", name) else "solid"


def check(font, nodes, shapes=SHAPES):
    text = encode(nodes, shapes)
    assert parse(text, shapes) == nodes
    frame, at, centre, edges, advance = reference(font[3], nodes)
    shaped, width = shape(font, padded_flow(text))
    glyf, scale = font[2], font[4]
    shaped, width = [(name, x / scale, y / scale) for name, x, y in shaped], width / scale
    assert abs(width - advance) <= 2, text

    texts, strokes, knees, markers, labels = [], [], [], [], []
    for name, x, y in shaped:
        boxes = [(x + x0, y + y0, x + x1, y + y1) for x0, y0, x1, y1 in contours(glyf, name, scale)]
        if name.startswith(("n_", "r_n_", "ch", "sc")):
            texts.append((name, x, y))
        elif name.startswith("lb_"):
            texts.append(("lb", x, y))
            labels.extend(boxes)
        elif name.startswith("kn_"):
            knees.append((x, y, boxes[0]))
        elif name.startswith(("head_", "tail_")) and "none" not in name:
            markers.append((name, x, y))
        else:
            strokes.extend((style_of(name), box) for box in boxes)

    def near(a, b):  # chained pieces round at every joint, at half the design units
        return abs(a - b) <= 4

    def matched(got, expected, what):
        left = list(got)
        for name, x, y in expected:
            found = next((g for g in left if g[0] == name and near(g[1], x) and near(g[2], y)), None)
            assert found, (what, "missing", name, x, y, sorted(g for g in left if g[0] == name)[:3], text)
            left.remove(found)
        assert not left, (what, "extra", left[:4], text)

    # Nodes and every text, exactly.
    expected = []
    for i, node in enumerate(nodes):
        x, y = at(*centre[i])
        tile = f"{node.shape}{G.bucket(node.label)}_{0 if node.color == 0 and node.shape not in G.PSEUDO else node.color or None}"
        expected += [(f"n_{tile}", x, y), (f"r_n_{tile}", x, y)]
        lines = node.label.split("\n")
        for line, down in zip(lines, [G.TEXT_DOWN] if len(lines) == 1 else G.LINES_DOWN):
            start = x - len(line) * 30
            expected += [(f"ch{ord(c)}", start + n * 60, y - down) for n, c in enumerate(line) if c != " "]
    for e in edges:
        if e["label"]:
            x, y = at(*e["label"])
            label = e["edge"].label
            start = x - len(label) * G.SMALL_CHAR // 2
            expected += [("lb", 0, 0)]
            expected += [(f"sc{ord(c)}", start + n * G.SMALL_CHAR, y - G.LABEL_DOWN)
                         for n, c in enumerate(label) if c != " "]
    matched([(n, 0, 0) if n == "lb" else (n, x, y) for n, x, y in texts], expected, "text")

    marks = []
    for e in edges:
        for end, marker in (("tail", e["edge"].tail), ("head", e["edge"].head)):
            if marker:
                marks.append((f"{end}_{marker}", *at(*e[end])))
    matched(markers, marks, "marker")

    # The lines: every expected one drawn in its style, nothing else drawn.
    paths = [[at(*p) for p in e["line"]] for e in edges]
    corners = [p for path in paths for p in path[1:-1]]
    for x, y, _ in knees:
        assert any(near(x, cx) and near(y, cy) for cx, cy in corners), ("knee off a corner", x, y, text)
    ink = [box for _, box in strokes] + [box for _, _, box in knees]
    for e, path in zip(edges, paths):
        (u, v), style = e["line"][-1], e["edge"].style
        path = path[:-1] + [at(u - (G.ARROW if e["edge"].head else 0), v)]
        if e["edge"].tail:
            u, v = e["line"][0]
            path = [at(u + G.ARROW, v)] + path[1:]
        gap = G.PERIOD - G.DASH if style == "dotted" else 2
        for n, (a, b) in enumerate(zip(path, path[1:])):
            for x, y in along(a, b):
                if any(abs(x - cx) < BEND and abs(y - cy) < BEND for cx, cy in (a, b) if (cx, cy) in corners):
                    continue  # the knee turns here, off the corner itself
                assert any(inside(box, x, y, gap) for box in ink), ("gap", a, b, (x, y), text)
                if n == len(path) - 2:  # the run into the port is the edge's own
                    assert any(inside(box, x, y, gap) for s, box in strokes if s == style), \
                        ("style", style, a, b, (x, y), text)
    segments = [segment_box(a, b, G.THICK / 2 + 2) for path in paths for a, b in zip(path, path[1:])]
    for _, box in strokes:
        assert any(inside(s, *box[:2]) and inside(s, *box[2:]) for s in segments), ("stray", box, text)

    check_clear(frame, at, centre, nodes, edges, paths, labels, text)


def check_clear(frame, at, centre, nodes, edges, paths, labels, text):
    """No line enters a node, lines of different sources never run along each
    other (but into the middle of a small node), and labels touch nothing but
    their own line."""
    boxes = [node_box(frame, at, c, n) for c, n in zip(centre, nodes)]
    shrunk = [(b[0] + LINE, b[1] + LINE, b[2] - LINE, b[3] - LINE) for b in boxes]
    for path in paths:
        for a, b in zip(path, path[1:]):
            for x, y in along(a, b):
                for node, box in zip(nodes, shrunk):
                    # Lines end on an outline, which the box of a pointed or round node holds.
                    if node.shape in ("rect", "subroutine"):
                        assert not inside(box, x, y), ("line in a node", node, (x, y), text)
    # The last runs into a small node, which its edges share.
    segments = [(a, b, e["source"], e["target"] if nodes[e["target"]].shape in G.POINTS and n >= len(path) - 4 else None)
                for e, path in zip(edges, paths) for n, (a, b) in enumerate(zip(path, path[1:]))]
    for i, (a, b, source, joint) in enumerate(segments):
        for c, d, other, other_joint in segments[i + 1:]:
            flat = a[1] == b[1]
            if source == other or joint is not None and joint == other_joint or flat != (c[1] == d[1]):
                continue
            run, across = (0, 1) if flat else (1, 0)
            shared = min(max(a[run], b[run]), max(c[run], d[run])) - max(min(a[run], b[run]), min(c[run], d[run]))
            assert not (abs(a[across] - c[across]) <= LINE and shared > LINE), ("overlap", a, b, c, d, text)
    labelled = [i for i, e in enumerate(edges) if e["edge"].label]
    for n, (i, label) in enumerate(zip(labelled, sorted_labels(edges, at, labels))):
        for box in boxes:
            assert not overlap(label, box), ("label on a node", label, box, text)
        for other in sorted_labels(edges, at, labels)[n + 1:]:
            assert not overlap(label, other), ("labels overlap", label, other, text)
        for j, (path, e) in enumerate(zip(paths, edges)):
            if j == i or e["source"] == edges[i]["source"]:
                continue
            for a, b in zip(path, path[1:]):
                assert not overlap(label, segment_box(a, b)), ("label on a line", label, a, b, text)


def sorted_labels(edges, at, labels):
    """The drawn label boxes in the order of their edges."""
    def centre(box):
        return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

    left = list(labels)
    out = []
    for e in edges:
        if e["label"]:
            x, y = at(*e["label"])
            out.append(left.pop(min(range(len(left)), key=lambda i: abs(centre(left[i])[0] - x) +
                                    abs(centre(left[i])[1] - y))))
    return out


def node(*sources, label="n", shape="rect"):
    return Node(label, shape, tuple(Edge(s) for s in sources))


def chart(*nodes):
    return with_ports(list(nodes))


def test_example(font):
    nodes = parse(EXAMPLE)
    assert [n.shape for n in nodes[:3]] == ["stadium", "rect", "diamond"]
    check(font, nodes)


@pytest.mark.parametrize("shape_name", SHAPES)
def test_shapes_take_every_port(font, shape_name):
    for count in (1, 2, 3, 4, 8):
        for label in ("in?", "x" * MAX_LINE):
            sources = [node() for _ in range(count)]
            edge_label = "lab" if count > CROWDED else "label"
            if count > CROWDED:
                label = label.ljust(14)
            check(font, chart(*sources, Node(label, shape_name, tuple(Edge(i, edge_label) for i in range(count)))))


def test_two_lines(font):
    check(font, chart(Node("Đơn hàng\nđã đặt", "diamond"), Node("short\nthe longer line..", "rect", (Edge(0),)),
                      Node("[a] | b^c\n\"x\" {y}", "circle", (Edge(1, "[|]^"),))))


@pytest.mark.parametrize("style", STYLES)
def test_styles_and_markers(font, style):
    for tail in MARKERS:
        for head in MARKERS:
            edge = lambda source, label=None: Edge(source, label, style, tail, head)
            check(font, chart(node(), node(0), Node("n", "diamond", (edge(0, "far"), edge(1))),
                              Node("n", "round", (edge(2),))))


def test_cycles_and_loops(font):
    loop = lambda target, **kind: Edge(target, "back", **kind)
    check(font, chart(Node("a", "rect", (), None, (loop(0),))))
    check(font, chart(node(), Node("b", "rect", (Edge(0),), None, (loop(0),))))
    check(font, chart(Node("a", "diamond", (), None, (Edge(0, style="dotted"),)),
                      Node("b", "rect", (Edge(0),), None, (Edge(1, "me"),)),
                      Node("c", "hexagon", (Edge(1),), None, (loop(0, style="thick", tail="arrow"), Edge(2)))))


def test_straight_and_bent_single_edges(font):
    check(font, chart(node(), node(0), node(1)))
    check(font, chart(node(), node(0), node(0), node(1, label="m"), node(2)))


def test_colors(font):
    check(font, chart(Node("a", "rect", (), 8), Node("b", "diamond", (Edge(0),), 1),
                      Node("c", "cylinder", (), 2)))


def test_every_color(font):
    check(font, chart(*(Node("a", "rect", (), color) for color in range(CLASSES + 1))))


def test_longest_chain_and_longest_span(font):
    nodes = [node()] + [node(i) for i in range(MAX_NODES - 2)]
    nodes.append(Node("end", "diamond", (Edge(MAX_NODES - 2, "near"), Edge(0, "far")), None, (Edge(0, "up"),)))
    check(font, chart(*nodes))


def test_capacity(font):
    label, short = "W" * MAX_LINE, "W" * MAX_CROWDED_LABEL
    # Every node, every edge, eight into one node, many running back.
    nodes = [Node(label, "diamond") for _ in range(8)]
    nodes += [Node(label, kind, tuple(Edge(s, short) for s in range(8))) for kind in ("rect", "trapezoid")]
    nodes += [Node(label, "rect") for _ in range(MAX_NODES - 10)]
    nodes[-1] = Node(label, "rect", (Edge(8), Edge(9)), None,
                     tuple(Edge(i, "W" * MAX_EDGE_LABEL) for i in range(2, 8)) +
                     tuple(Edge(i) for i in range(10, 19)) + (Edge(MAX_NODES - 1), Edge(19), Edge(20, short)))
    # The last node's edges leave no room for more.
    while sum(1 for _ in edges_of(nodes)) > MAX_EDGES:
        nodes[-1] = Node(label, "rect", nodes[-1].edges, None, nodes[-1].back[:-1])
    nodes = with_ports(nodes)
    assert len(nodes) == MAX_NODES and sum(1 for _ in edges_of(nodes)) == MAX_EDGES
    check(font, nodes)


def random_nodes(rng, most=MAX_NODES, edges_most=MAX_EDGES, line_most=MAX_LINE):
    count = rng.randint(1, most)
    taken, edges = [0] * count, 0
    forward, back = [[] for _ in range(count)], [[] for _ in range(count)]

    def text(limit):
        value = "".join(rng.choice(TEXT_CHARS) for _ in range(rng.randint(1, limit)))
        return value if value.strip() else "a"

    def edge(end, target, store):
        nonlocal edges
        if edges < edges_most and taken[target] < MAX_INCOMING:
            taken[target] += 1
            edges += 1
            store.append(Edge(end, "?" if rng.random() < 0.5 else None, rng.choice(list(STYLES)),
                              rng.choice((None, None, None, "arrow", "circle", "cross")),
                              rng.choice(("arrow", "arrow", None, "circle", "cross"))))

    for i in range(count):
        for source in rng.sample(range(i), min(i, rng.choice((0, 1, 1, 2, 3, 6)))):
            edge(source, i, forward[i])
        if rng.random() < 0.2:
            target = rng.randint(0, i)
            edge(target, target, back[i])
    nodes = [Node(text(line_most) + ("\n" + text(line_most) if rng.random() < 0.2 else ""), rng.choice(list(SHAPES)),
                  tuple(forward[i]), rng.choice((None, 1, 8)), tuple(back[i])) for i in range(count)]
    counts = incoming(nodes)
    label = lambda e, target: e if e.label is None else replace(
        e, label=text(MAX_CROWDED_LABEL if counts[target] > CROWDED else MAX_EDGE_LABEL))
    nodes = [replace(n, edges=tuple(label(e, i) for e in n.edges), back=tuple(label(e, e.node) for e in n.back),
                     label="\n".join(line.ljust(14) if counts[i] > CROWDED else line for line in n.label.split("\n")))
             for i, n in enumerate(nodes)]
    return with_ports(nodes)


def test_random(font):
    rng = random.Random(7)
    for _ in range(80):
        check(font, random_nodes(rng, 8, 12))
    for _ in range(20):
        check(font, random_nodes(rng))


@pytest.mark.parametrize("text", [
    "A[x]",                                     # no terminator
    "B[x];",                                    # wrong letter
    "UA[x];",                                   # no such colour
    "A[];",                                     # no label
    "A[x);",                                    # mismatched closer
    "A[x|0->>A];",                              # an edge from itself that does not run back
    "A[x|0->><B]B[y];",                         # runs back to a later node
    "A[x]B[y|0->>A:];",                         # empty edge label
    "A[x]B[y|0->>A:123456789];",                # edge label too long
    "A[x]B[y|1->>A];",                          # ports disagree with the number of edges
    "A[" + "n" * 23 + "];",                     # node label too long
    "A[a^b^c];",                                # three lines
    "A[é̃];",                                    # unsupported character
])
def test_validator_rejects(text):
    with pytest.raises(FlowError):
        parse(text)


@pytest.mark.parametrize("nodes", [
    [node() for _ in range(MAX_NODES + 1)],
    [node() for _ in range(9)] + [node(*range(9))],
    [node() for _ in range(8)] + [node(*range(8)) for _ in range(MAX_EDGES // 8 + 1)],
])
def test_validator_rejects_oversize(nodes):
    with pytest.raises(FlowError):
        encode(with_ports(nodes[:MAX_NODES + 1]))
