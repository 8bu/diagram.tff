"""The compiler's own tests (`node --test`), and what it repeats of the grammar
and geometry that the fonts are built from."""
import json
import subprocess
from pathlib import Path

from fontc import flow_schema
from fontc import geometry as G
from fontc import schema
from fontc.jsdsl import call
from fontc.notation import CLASS_CHARS, MAX_MULTIPLICITY

ROOT = Path(__file__).parent.parent


def test_node():
    run = subprocess.run(["node", "--test"], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_golden_strings_are_in_the_grammar():
    for case in json.loads((ROOT / "tests" / "golden.json").read_text(encoding="utf-8"))["cases"]:
        if "text" in case:
            if case["font"].startswith("flowchart"):
                flow_schema.parse(case["text"].rstrip(schema.PAD_CHAR))
            else:
                schema.parse(case["text"])


def test_same_limits_and_characters_as_the_grammar():
    for name in ("MAX_TABLES", "CLASSES", "MAX_FIELDS", "MAX_REFS", "MAX_INCOMING", "MAX_TABLE_NAME",
                 "MAX_FIELD_NAME", "MAX_TYPE", "MAX_LABEL", "MAX_COMMENT"):
        assert call("limit", name) == getattr(schema, name), name
    for name in ("MAX_NODES", "MAX_EDGES", "MAX_EDGE_LABEL"):
        assert call("limit", name) == getattr(flow_schema, name), name
    assert call("limit", "THEMES") == len(schema.THEME)
    assert call("limit", "MAX_PORTS") == flow_schema.MAX_INCOMING
    assert call("limit", "MAX_NODE_LABEL") == flow_schema.MAX_LINE
    assert call("limit", "MAX_STATE_LABEL") == flow_schema.MAX_STATE_LINE
    assert call("limit", "CROWDED") == flow_schema.CROWDED
    assert call("limit", "MAX_CROWDED_LABEL") == flow_schema.MAX_CROWDED_LABEL
    keys = list(range(schema.MAX_FIELDS + 1))
    assert call("labelLimits", keys) == [schema.label_limit(n) for n in keys]
    chars = [chr(n) for n in range(0x3000)]
    for name, allowed in (("erdChar", schema.TEXT_CHARS), ("flowChar", flow_schema.TEXT_CHARS)):
        assert call("accepted", [name, chars]) == sorted(allowed), name
    assert call("accepted", ["classChar", chars]) == sorted(CLASS_CHARS)
    assert call("limit", "MAX_MULTIPLICITY") == MAX_MULTIPLICITY


def test_same_geometry_as_the_fonts():
    """The order of a top-down ERD is chosen by where the font will draw its lines."""
    def js(*args):
        return call("geometry", args)

    assert (js("ROW"), js("SIDE"), js("NUDGE")) == (G.ROW, G.TB_MARGINS[1], G.NUDGE)
    for n in range(1, schema.MAX_INCOMING + 1):
        for end in (0, 1):
            for wide in (0, 1):
                for slot, i in ((0, 0), (3, n // 2), (30, n - 1)):
                    assert js("portX", slot, i, n, end, wide) == G.port_x(slot, i, n, end, wide)
    for lanes in range(2 * schema.MAX_REFS + 1):
        assert js("band", lanes) == G.band(lanes)
        assert js("fromTop", lanes) == G.from_top(lanes)
        assert js("fromBottom", lanes) == G.from_bottom(lanes)
        assert js("sideChannel", lanes) == G.side_channel(lanes)

    def table(name="t", fields=0, ref=None, **texts):
        field = schema.Field(texts.get("field", "n"), texts.get("type", "int"), ref=ref, comment=texts.get("note", ""))
        return schema.Table(name, (field,) * fields)

    for edge, over in ((0, False), (1, True)):
        for tables in ([table("x" * (G.NARROW_TITLE + edge))],
                       [table(fields=1, field="x" * (G.NARROW_NAME + edge))],
                       [table(fields=1, type="x" * (G.NARROW_TYPE + edge))],
                       [table(fields=1, note="x" * (G.NARROW_COMMENT + edge))],
                       [table(), table(fields=G.NARROW_KEYS + edge, ref=(0, 0))],
                       [table(), *[table(fields=1, ref=(0, 0))] * (G.NARROW_INCOMING + edge)]):
            plain = [{"name": t.name, "fields": [vars(f) for f in t.fields]} for t in tables]
            assert js("isWide", plain) == G.is_wide(tables) == over, tables
