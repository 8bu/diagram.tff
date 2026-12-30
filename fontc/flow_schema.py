"""The bounded flowchart grammar: limits, parser/validator and encoder.

    A[label]Bd[label|0-->A]2Cr[two^lines|0.->A:label|0->><B];

A node is an optional colour (a capital, `FLOW_MARKS`), its letter, an optional shape letter (none:
a rectangle), and `[label cells]`; `^` breaks the label into two lines. A cell
is one edge: `|`, its port on the target, its line style, its marker at the
source and at the target, then `X` for an edge from the earlier node X, or `<X`
for an edge to the node X, which is this node or an earlier one (it runs back:
a cycle or a self-loop). `:label` may follow. Ports number the edges into one
node from left to right. Node letters run A..X in declaration order, which
is also the order of the nodes of a rank.

The font does not check any of this: validate before shaping.
"""
import re
from dataclasses import dataclass, replace

from .schema import CLASS_MARKS, CLASSES, TEXT_CHARS as ERD_CHARS

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWX"
MAX_NODES = len(LETTERS)  # more of either does not fit a font's GSUB lookup list
MAX_EDGES = 36
MAX_INCOMING = 8
MAX_LINE = 22             # of a node label, which has one line or two
MAX_STATE_LINE = 18       # the same of a state
MAX_EDGE_LABEL = 8
MAX_CROWDED_LABEL = 4     # of an edge into a node with more than CROWDED edges
CROWDED = 4
TEXT_CHARS = ERD_CHARS + '"'
FLOW_MARKS = "T" + CLASS_MARKS  # the colour of a node in a string, by its number
# A label cannot hold these: the string writes them as U+2200 on.
ESCAPES = {c: chr(0x2200 + n) for n, c in enumerate("[]|^")}
# The letter of each shape.
SHAPES = {"rect": "", "round": "r", "stadium": "s", "diamond": "d", "circle": "o", "double": "w", "hexagon": "h",
          "cylinder": "c", "subroutine": "u", "asymmetric": "a", "lean_right": "p", "lean_left": "q",
          "trapezoid": "t", "inv_trapezoid": "v"}
STYLES = {"solid": "-", "dotted": ".", "thick": "="}
MARKERS = {None: "-", "arrow": ">", "circle": "o", "cross": "x"}
# The code of each port: (edges into the node, its number).
PORTS = [(m, j) for m in range(1, MAX_INCOMING + 1) for j in range(m)]
PORT_CODES = "0123456789abcdefghijklmnopqrstuvwxyz"


def state_shapes(down):
    """The letters of a state diagram's shapes; `down`: its edges run up or down."""
    return {"round": "r", "start": "b", "end": "e", "choice": "k", ("fork" if down else "vfork"): "f"}


@dataclass(frozen=True)
class Edge:
    node: int                  # the source; of an edge that runs back, the target
    label: str | None = None
    style: str = "solid"
    tail: str | None = None    # the marker at the source
    head: str | None = "arrow"  # at the target
    port: int = 0              # number among the edges into the target


@dataclass(frozen=True)
class Node:
    label: str                 # `\n` between two lines
    shape: str = "rect"
    edges: tuple[Edge, ...] = ()  # from earlier nodes
    color: int | None = None   # 0: white; 1-19: a class; None: the theme's colours
    back: tuple[Edge, ...] = ()   # to this node or earlier ones


class FlowError(ValueError):
    pass


def edges_of(nodes):
    """(source, target, edge, runs back) of every edge, in the order of the string."""
    for i, node in enumerate(nodes):
        for edge in node.edges:
            yield edge.node, i, edge, False
        for edge in node.back:
            yield i, edge.node, edge, True


def incoming(nodes):
    counts = [0] * len(nodes)
    for _, target, _, _ in edges_of(nodes):
        counts[target] += 1
    return counts


def with_ports(nodes):
    """The same chart, the ports of each node numbered in the order of the string."""
    taken = [0] * len(nodes)

    def port(target, edge):
        taken[target] += 1
        return replace(edge, port=taken[target] - 1)

    return [replace(node, edges=tuple(port(i, e) for e in node.edges), back=tuple(port(e.node, e) for e in node.back))
            for i, node in enumerate(nodes)]


def _check_text(what, value, limit):
    if not 1 <= len(value) <= limit:
        raise FlowError(f"{what} {value!r} must have 1-{limit} characters")
    bad = sorted(set(value) - set(TEXT_CHARS))
    if bad:
        raise FlowError(f"{what} {value!r} has unsupported characters {''.join(bad)!r}")


def validate(nodes, shapes=SHAPES):
    if not 1 <= len(nodes) <= MAX_NODES:
        raise FlowError(f"need 1-{MAX_NODES} nodes, got {len(nodes)}")
    max_line = MAX_LINE if shapes is SHAPES else MAX_STATE_LINE
    for i, node in enumerate(nodes):
        lines = node.label.split("\n")
        if len(lines) > 2:
            raise FlowError(f"node label {node.label!r} takes at most two lines")
        for line in lines:
            _check_text("node label", line, max_line)
        if node.shape not in shapes:
            raise FlowError(f"node {node.label!r} has unknown shape {node.shape!r}")
        if node.color not in (None, *range(CLASSES + 1)):
            raise FlowError(f"node {node.label!r} colour must be 0-{CLASSES}")
        if not all(0 <= e.node < i for e in node.edges):
            raise FlowError(f"node {node.label!r} must have edges from earlier nodes only")
        if not all(0 <= e.node <= i for e in node.back):
            raise FlowError(f"node {node.label!r} runs back to a later node")
    edges = list(edges_of(nodes))
    if len(edges) > MAX_EDGES:
        raise FlowError(f"at most {MAX_EDGES} edges, got {len(edges)}")
    counts, ports = incoming(nodes), set()
    for _, target, edge, _ in edges:
        if counts[target] > MAX_INCOMING:
            raise FlowError(f"node {nodes[target].label!r} has more than {MAX_INCOMING} incoming edges")
        if not 0 <= edge.port < counts[target] or (target, edge.port) in ports:
            raise FlowError(f"bad port {edge.port} of node {nodes[target].label!r}")
        ports.add((target, edge.port))
        if edge.style not in STYLES or edge.tail not in MARKERS or edge.head not in MARKERS:
            raise FlowError(f"unknown kind of edge: {edge}")
        if edge.label is not None:
            _check_text("edge label", edge.label,
                        MAX_CROWDED_LABEL if counts[target] > CROWDED else MAX_EDGE_LABEL)
    return nodes


def escape(text):
    return "".join(ESCAPES.get(c, c) for c in text)


_UNESCAPE = str.maketrans({mark: c for c, mark in ESCAPES.items()})
_STYLE_OF = {mark: style for style, mark in STYLES.items()}
_MARKER_OF = {mark: marker for marker, mark in MARKERS.items()}
_CELL = re.compile(r"([0-9a-z])([-.=])([->ox])([->ox])(<?)([A-X])(?::(.*))?")


def parse(text, shapes=SHAPES):
    if not text.endswith(";"):
        raise FlowError("chart must end with ';'")
    shape_of = {letter: shape for shape, letter in shapes.items()}
    node_at = re.compile(rf"([{FLOW_MARKS}]?)([A-X])([{''.join(shape_of)}]?)\[([^\[\]]*)\]")
    nodes, counts, at = [], {}, 0
    while at < len(text) - 1:
        found = node_at.match(text, at)
        if not found or len(nodes) >= MAX_NODES or found[2] != LETTERS[len(nodes)]:
            raise FlowError(f"expected node {LETTERS[len(nodes) % MAX_NODES]} at offset {at}")
        label, *cells = found[4].split("|")
        edges, back = [], []
        for cell in cells:
            part = _CELL.fullmatch(cell)
            if not part or PORT_CODES.index(part[1]) >= len(PORTS):
                raise FlowError(f"bad edge {cell!r}")
            m, j = PORTS[PORT_CODES.index(part[1])]
            node = LETTERS.index(part[6])
            target = node if part[5] else len(nodes)
            if counts.setdefault(target, m) != m:
                raise FlowError(f"bad edge {cell!r}: ports of one node disagree")
            label_of = None if part[7] is None else part[7].translate(_UNESCAPE)
            (back if part[5] else edges).append(
                Edge(node, label_of, _STYLE_OF[part[2]], _MARKER_OF[part[3]], _MARKER_OF[part[4]], j))
        nodes.append(Node(label.replace("^", "\n").translate(_UNESCAPE), shape_of[found[3]], tuple(edges),
                          FLOW_MARKS.index(found[1]) if found[1] else None, tuple(back)))
        at = found.end()
    validate(nodes, shapes)
    for target, m in counts.items():
        if incoming(nodes)[target] != m:
            raise FlowError(f"node {LETTERS[target]} has {incoming(nodes)[target]} edges, its ports say {m}")
    return nodes


def encode(nodes, shapes=SHAPES):
    validate(nodes, shapes)
    counts, out = incoming(nodes), []

    def cell(edge, target, back):
        code = PORT_CODES[PORTS.index((counts[target], edge.port))]
        label = "" if edge.label is None else f":{escape(edge.label)}"
        return (f"{code}{STYLES[edge.style]}{MARKERS[edge.tail]}{MARKERS[edge.head]}"
                f"{'<' if back else ''}{LETTERS[edge.node]}{label}")

    for i, (letter, node) in enumerate(zip(LETTERS, nodes)):
        cells = ["^".join(escape(line) for line in node.label.split("\n"))]
        cells += [cell(e, i, False) for e in node.edges] + [cell(e, e.node, True) for e in node.back]
        out.append(f"{'' if node.color is None else FLOW_MARKS[node.color]}{letter}{shapes[node.shape]}[{'|'.join(cells)}]")
    return "".join(out) + ";"
