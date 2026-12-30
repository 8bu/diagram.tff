"""Shape state diagrams with native HarfBuzz and compare with the flowcharts'
independent layout (`test_flow`). Run `uv run -m fontc.build` first."""
import random
import re
from dataclasses import replace

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from fontc import flow_geometry as G
from fontc.core import ROOT
from fontc.flow_build import STATE_FONTS
from fontc.flow_schema import CROWDED, MAX_STATE_LINE, Edge, Node, parse, state_shapes, with_ports
from fontc.jsdsl import compile_source
from test_flow import check, random_nodes


@pytest.fixture(scope="module", params=G.DIRECTIONS)
def font(request):
    path = STATE_FONTS[request.param]
    face = hb.Face(hb.Blob.from_file_path(str(path)))
    tt = TTFont(path)
    return hb.Font(face), tt.getGlyphOrder(), tt["glyf"], request.param, tt["head"].unitsPerEm / 1000


def shapes_of(font):
    return state_shapes(font[3] in ("TD", "BT"))


def pseudo(shape, *edges, back=()):
    return Node(" ", shape, edges, None, back)


def random_states(rng, shapes, *args):
    """A random chart of states and pseudostates, joined as a state diagram joins them."""
    def plain(edges):
        return tuple(replace(e, style="solid", tail=None, head="arrow") for e in edges)

    def state(node):
        shape = rng.choice(list(shapes))
        label = node.label if shape == "round" else " "
        return replace(node, shape=shape, label=label, edges=plain(node.edges), back=plain(node.back))

    return [state(node) for node in random_nodes(rng, *args, line_most=MAX_STATE_LINE)]


@pytest.mark.parametrize("example", [p.name for p in sorted((ROOT / "examples").glob("*.mmd"))
                                     if "\nstateDiagram-v2" in p.read_text(encoding="utf-8")])
def test_examples(font, example):
    source = (ROOT / "examples" / example).read_text(encoding="utf-8")
    source = re.sub(r" +direction \w+\n", "", source).replace(
        "stateDiagram-v2", f"stateDiagram-v2\n  direction {font[3].replace('TD', 'TB')}")
    check(font, parse(compile_source(source), shapes_of(font)), shapes_of(font))


@pytest.mark.parametrize("kind", ["start", "end", "choice", "fork", "round"])
def test_shapes_take_every_port(font, kind):
    shapes = shapes_of(font)
    if kind == "fork" and kind not in shapes:
        kind = "vfork"
    for count in (1, 2, 3, 4, 5, 8):
        label = "lab" if count > CROWDED else "label"
        sources = [Node("state", "round") for _ in range(count)]
        edges = tuple(Edge(i, label) for i in range(count))
        target = Node("state".ljust(14), kind, edges) if kind == "round" else pseudo(kind, *edges)
        check(font, with_ports([*sources, target]), shapes)


def test_loops_back_into_small_nodes(font):
    shapes = shapes_of(font)
    bar = "fork" if "fork" in shapes else "vfork"
    check(font, with_ports([
        pseudo("start"), pseudo("choice", Edge(0)), Node("a", "round", (Edge(1, "go"),), None, (Edge(1, "again"),)),
        pseudo(bar, Edge(2), back=(Edge(1),)), Node("b", "round", (Edge(3),), None, (Edge(4, "me"), Edge(3))),
        pseudo("end", Edge(4), Edge(2, "stop"))]), shapes)


def test_random(font):
    shapes, rng = shapes_of(font), random.Random(8)
    for _ in range(60):
        check(font, random_states(rng, shapes, 8, 12), shapes)
    for _ in range(20):
        check(font, random_states(rng, shapes), shapes)
