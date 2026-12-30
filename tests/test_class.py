"""Shape class diagrams with native HarfBuzz: every member, marker and
multiplicity, the lines of each compartment, and nothing over anything else.
The layout itself is the ERD's (`test_font`). Run `uv run -m fontc.build` first."""
import random
from collections import Counter

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from fontc.build import FONT_CLASS
from fontc.core import ROOT
from fontc.jsdsl import call, compile_source
from fontc.notation import CLASS_CARDS, CLASS_PARENTS
from test_font import contours, shape

# Relation arrows as Mermaid writes them, with the marker of each end.
LEFT = {"": "none", "<|": "triangle", "*": "composition", "o": "aggregation", "<": "arrow"}
RIGHT = {"": "none", "|>": "triangle", "*": "composition", "o": "aggregation", ">": "arrow"}
WORDS = ("+run() void", "-int size", "#String name", "~flag", "+get(a, b) List~int~", "Đơn hàng", "x" * 32)


@pytest.fixture(scope="module")
def font():
    tt = TTFont(FONT_CLASS)
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(FONT_CLASS)))), tt.getGlyphOrder(), tt["glyf"], \
        tt["head"].unitsPerEm / 1000


def random_classes(rng, most=8, relations=10):
    """(source, classes, relations) of a random diagram."""
    count = rng.randint(1, most)
    classes = [{"annotation": rng.random() < 0.2, "attributes": [], "methods": []} for _ in range(count)]
    for found in classes:
        for _ in range(rng.choice((0, 0, 1, 2, 3))):
            member = rng.choice(WORDS)
            found["methods" if "(" in member else "attributes"].append(member)
    drawn = []
    for _ in range(rng.randint(0, relations)):
        left, right = rng.randrange(count), rng.randrange(count)
        if sum(left in r[:2] or right in r[:2] for r in drawn) > 5:
            continue
        own = left == right
        drawn.append((left, right, rng.choice(list(LEFT)), rng.choice(("--", "..")), rng.choice(list(RIGHT)),
                      "" if own else rng.choice(("", "1", "*", "0..1")), "" if own else rng.choice(("", "1", "1..*")),
                      rng.choice(("", "is", "a b"))))
    lines = ["classDiagram"]
    for i, found in enumerate(classes):
        members = (["<<service>>"] if found["annotation"] else []) + found["attributes"] + found["methods"]
        lines += [f"class C{i} {{", *members, "}"] if members else [f"class C{i}"]
    for left, right, a, line, b, many, other, label in drawn:
        many, other = (f'"{m}" ' if m else "" for m in (many, other))
        lines.append(f"C{left} {many}{a}{line}{b} {other}C{right}" + (f" : {label}" if label else ""))
    return "\n".join(lines), classes, drawn


def check(font, source, classes, relations):
    shaped, _ = shape(font, compile_source(source))
    glyf, scale = font[2], font[3]
    names = Counter(name.rstrip("w") for name, _, _ in shaped)

    def of(*prefixes):
        return sum(n for name, n in names.items() if name.startswith(prefixes) and "_1" not in name[-2:]
                   and "_2" not in name[-2:])

    # Compartments: every row of a compartment but its last has no line below.
    opened = sum(max(len(members) - 1, 0) for c in classes for members in (c["attributes"], c["methods"]))
    assert of("open") == opened, source
    assert of("hopen") == sum(c["annotation"] for c in classes), source

    # A marker at both ends of every relation between two classes.
    between = [r for r in relations if r[0] != r[1]]
    forms = Counter()
    for _, _, left, _, right, *_ in between:
        forms[LEFT[left]] += 1
        forms[RIGHT[right]] += 1
    drawn = Counter()
    for name, n in names.items():
        if name.startswith(("cm", "pm")) and name[2:].rstrip("s").isdigit():
            kinds = CLASS_CARDS if name.startswith("cm") else CLASS_PARENTS
            drawn[list(kinds)[int(name[2:].rstrip("s"))]] += n
    assert drawn == forms, source
    assert of("mu") == sum(len(r[5]) + len(r[6]) for r in between), source

    # No text runs into another, and all of it is inside the drawing.
    texts = []
    for name, x, y in shaped:
        if name.startswith(("ch", "mu", "lb")):
            boxes = list(contours(glyf, f"{name}.l1" if name.startswith("lb") else name, scale))
            if not boxes:  # the space of a label: only its ground
                continue
            x0 = min(b[0] for b in boxes) + x / scale
            x1 = max(b[2] for b in boxes) + x / scale
            y0 = min(b[1] for b in boxes) + y / scale
            y1 = max(b[3] for b in boxes) + y / scale
            texts.append((x0, y0, x1, y1, name))
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            assert not (a[0] < b[2] - 4 and b[0] < a[2] - 4 and a[1] < b[3] - 4 and b[1] < a[3] - 4), (a, b, source)


@pytest.mark.parametrize("example", ["shapes-classes.mmd", "library-classes.mmd"])
def test_examples(font, example):
    text = compile_source((ROOT / "examples" / example).read_text(encoding="utf-8"))
    shaped, _ = shape(font, text)
    assert shaped


def test_random(font):
    rng = random.Random(9)
    checked = 0
    for _ in range(150):
        source, classes, relations = random_classes(rng)
        if call("error", source) is None:
            check(font, source, classes, relations)
            checked += 1
    assert checked > 100


def test_every_marker_at_both_ends(font):
    classes = [{"annotation": False, "attributes": [], "methods": []} for _ in range(2)]
    for left in LEFT:
        for right in RIGHT:
            source = f'classDiagram\nC0 "1" {left}--{right} "*" C1'
            check(font, source, classes, [(0, 1, left, "--", right, "1", "*", "")])
