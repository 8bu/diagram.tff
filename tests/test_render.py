"""Draw diagrams in Chromium and look for every line's ink where it belongs.

Chromium shapes with its own HarfBuzz, which has read a lookup differently from
the one the other tests use: lines stepped sideways or lost their horizontal
run there alone. So the expected lines come from native HarfBuzz, whose layout
the other tests check, and the pixels from the browser.

Run `uv run -m fontc.build` and, once, `uv run playwright install chromium` first.
That is Chromium 161; `uv run --with playwright==1.65.0 pytest tests/test_render.py`
draws in Chromium 158.
"""
import base64
import random
import re

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

from fontc import geometry as G
from fontc.build import FONT, FONT_CLASS, FONT_LR
from fontc.flow_build import FONTS as FLOW_FONTS, STATE_FONTS
from fontc.seq_build import FONT as SEQ_FONT
from fontc.seq_schema import encode as encode_sequence
from fontc.core import LINE, ROOT
from fontc.flow_schema import encode as encode_flow, state_shapes
from fontc.jsdsl import call, compile_source, padded, padded_flow, separate_ports
from fontc.schema import PAD_CHAR, Field, SchemaError, encode
from test_flow import random_nodes
from test_seq import random_diagram
from test_class import random_classes
from test_state import random_states
from test_font import FLAT, ID, UPRIGHT, contours, dense_tables, fk, random_tables, shape, table

# A solid line piece of a flowchart: a dotted one ends in `d`, a thick one in `t`.
FLOW_PIECE = re.compile(r"(V1|VL|FULL|H|H0|Ho|HA|HB|VC|VN|HC|HD|HE|V2)_.*\d$|(trunk|tip)\d+(_w\d)?$")
SIZE = 200       # font size in CSS px: an ERD line is 2.8 px wide, a step of 30 units 6 px
STEP = 20        # design units between samples along a line
OFF = 1.5        # px a line's middle may be from where it belongs
MARKER = 2 * min(G.RADIUS), max(2 * max(G.BAR), 135)  # size of a marker's contour

# Looks across each sample for the line: its ink must be there, and centred.
# A run wider than one line is a crossing, a border or two lanes: it says nothing.
PROBE = """async ([font, size, text, width, height, x, y, samples, off, ink]) => {
    const face = new FontFace('Probe', `url(data:font/ttf;base64,${font})`);
    document.fonts.add(await face.load());
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const pen = canvas.getContext('2d', {willReadFrequently: true});
    pen.fillStyle = '#fff';
    pen.fillRect(0, 0, width, height);
    pen.font = `${size}px Probe`;
    pen.fontKerning = 'normal';
    pen.fillStyle = '#000';
    pen.fillText(text, x, y);
    document.fonts.delete(face);
    const image = pen.getImageData(0, 0, width, height).data;
    const dark = (px, py) => {
        const i = 4 * (py * width + px);
        return 0.3 * image[i] + 0.6 * image[i + 1] + 0.1 * image[i + 2] < ink;
    };
    const failed = [];
    for (const [sx, sy, upright, name] of samples) {
        // Pixel n covers n to n + 1 along the axis across the line.
        const across = upright ? sx : sy, along = Math.floor(upright ? sy : sx);
        const at = n => upright ? dark(n, along) : dark(along, n);
        let n = Math.floor(across);
        if (!at(n)) n += at(n - 1) ? -1 : at(n + 1) ? 1 : 0;
        if (!at(n)) { failed.push(['missing', name, sx, sy]); continue; }
        let lo = n, hi = n;
        while (hi - lo < 14 && at(lo - 1)) lo--;
        while (hi - lo < 14 && at(hi + 1)) hi++;
        if (hi - lo < 4 && Math.abs((lo + hi + 1) / 2 - across) > off)
            failed.push(['stepped', name, sx, sy]);
    }
    return failed;
}"""


def covers(box, x, y, margin):
    return box[0] - margin <= x <= box[2] + margin and box[1] - margin <= y <= box[3] + margin


class Drawer:
    def __init__(self, page, path, ink=180):
        self.page, self.ink = page, ink  # a pixel darker than `ink` is a line's
        tt = TTFont(path)
        self.glyf, self.scale = tt["glyf"], tt["head"].unitsPerEm / 1000
        face = hb.Face(hb.Blob.from_file_path(str(path)))
        font = hb.Font(face)
        font.scale = (1000, 1000)
        self.font = font, tt.getGlyphOrder(), self.glyf
        self.data = base64.b64encode(path.read_bytes()).decode()

    def boxes(self, name, x, y):
        return [(x + x0, y + y0, x + x1, y + y1) for x0, y0, x1, y1 in contours(self.glyf, name, self.scale)]

    def check(self, text):
        shaped, _ = shape(self.font, text)
        lines, hidden = [], []
        for name, x, y in shaped:
            boxes = self.boxes(name, x, y)
            if name.startswith("life"):  # a sequence diagram: lifelines and solid arrows
                lines += [(True, box, name) for box in boxes]
            elif name.startswith("msg") and not name.endswith("d"):
                for box in boxes:
                    w, h = box[2] - box[0], box[3] - box[1]
                    if min(w, h) == LINE and max(w, h) > 100:
                        lines.append((h > w, box, name))
                    else:
                        hidden.append(box)
            elif FLOW_PIECE.match(name):
                for box in boxes:  # a flowchart's solid lines; markers and dashes cover what is under them
                    w, h = box[2] - box[0], box[3] - box[1]
                    if min(w, h) == LINE and max(w, h) > 100:
                        lines.append((h > w, box, name))
                    else:
                        hidden.append(box)
            elif name.startswith(("n_", "r_n_", "kn_")):  # a knee widens a line it turns beside
                hidden += boxes
            elif name.startswith(("num", "note", "tab", "box")) or (name[:1] == "b" and name[1:].isdigit()) \
                    or name.startswith("ch"):
                hidden += boxes
            elif UPRIGHT.match(name) or FLAT.match(name):
                upright = bool(UPRIGHT.match(name))
                for box in boxes:
                    if name.startswith(("h1", "cm")) and MARKER[0] <= max(box[2] - box[0], box[3] - box[1]) <= MARKER[1]:
                        hidden.append(box)  # a marker drawn with its line
                    elif not name.startswith("tip_"):
                        lines.append((upright, box, name))
            elif name.startswith("loop"):  # look for the far side of the loop
                lines += [(True, box, name) for box in boxes
                          if box[2] - box[0] == G.LINE and abs(abs((box[0] + box[2]) / 2 - x) - G.LOOP) <= 2]
            elif name.startswith(("lb", "sc", "pm", "cm", "tip", "hdr", "row", "plain", "joined", "head_", "tail_",
                                  "H_", "H0_", "Ho_", "V1_", "VL_", "FULL_", "HA_", "HB_", "VC_", "VN_", "HC_",
                                  "HD_", "HE_", "V2_", "trunk")):
                hidden += boxes  # text, markers and tables cover what is under them
        everything = [box for _, box, _ in lines] + hidden
        left, bottom = min(b[0] for b in everything) - 50, min(b[1] for b in everything) - 50
        right, top = max(b[2] for b in everything) + 50, max(b[3] for b in everything) + 50
        px = SIZE / 1000
        samples = []
        for upright, (x0, y0, x1, y1), name in lines:
            start, end = (y0, y1) if upright else (x0, x1)
            middle = (x0 + x1) / 2 if upright else (y0 + y1) / 2
            # Off the piece's ends, where it meets corners and boxes.
            for n in range(max(1, int((end - start - 20) // STEP))):
                along = min(start + 10 + n * STEP, (start + end) / 2 if end - start < 40 else end - 10)
                x, y = (middle, along) if upright else (along, middle)
                if not any(covers(box, x, y, 25) for box in hidden):
                    samples.append(((x - left) * px, (top - y) * px, upright, name))
        if not lines:
            return  # no relationship
        assert samples, text
        width, height = int((right - left) * px) + 1, int((top - bottom) * px) + 1
        failed = self.page.evaluate(PROBE, [self.data, SIZE, text, width, height, -left * px, top * px, samples, OFF, self.ink])
        assert not failed, (len(failed), failed[:6], text[:80], width, height)


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser.new_page()
        browser.close()


def erd_cases(seed, count, ports=False):
    """Dense and random schemas, after the smallest ones: a straight line, a bent one."""
    yield encode([table(ID), table(fk(0))])
    yield encode([table(ID), table(ID), table(fk(0))])
    yield encode([table(ID, Field("", "", ref=(0, 0), label="self")),
                  table(ID, fk(0), Field("", "", ref=(1, 0), dashed=True))])
    rng = random.Random(seed)
    for n in range(count):
        tables = (dense_tables if n % 2 else random_tables)(rng)
        try:
            yield encode(separate_ports(tables) if ports else tables)
        except SchemaError:
            continue  # the rows that `separate_ports` adds can fill a table


def test_top_down_lines(page):
    drawer = Drawer(page, FONT)
    # Seed 118 holds the random schema that needed the most padding.
    for text in [*erd_cases(44, 60), *erd_cases(118, 6)]:
        drawer.check(padded(text))


def test_top_down_examples(page):
    """The strings as `dsl.js` emits them, padding and all."""
    drawer = Drawer(page, FONT)
    sources = [path.read_text(encoding="utf-8") for path in sorted((ROOT / "examples").glob("*.mmd"))]
    for source in sources:
        if source.count("erDiagram") and "direction LR" not in source:
            drawer.check(padded(compile_source(source)))


def test_padding_takes_no_room(page):
    """In DOM text, so that CSS lays the box out: as wide as native HarfBuzz says."""
    text = padded(compile_source((ROOT / "examples" / "ecommerce.mmd").read_text(encoding="utf-8")))
    drawer = Drawer(page, FONT)
    _, advance = shape(drawer.font, text.rstrip(PAD_CHAR))
    width = page.evaluate("""async ([font, text]) => {
        const face = new FontFace('Box', `url(data:font/ttf;base64,${font})`);
        document.fonts.add(await face.load());
        const span = document.body.appendChild(document.createElement('span'));
        span.style.cssText = 'font: 100px Box; white-space: pre';
        span.textContent = text;
        const {width} = span.getBoundingClientRect();
        span.remove();
        document.fonts.delete(face);
        return width;
    }""", [drawer.data, text])
    assert width == pytest.approx(advance / 10, abs=1)


def test_left_to_right_lines(page):
    drawer = Drawer(page, FONT_LR)
    for text in erd_cases(45, 15, ports=True):
        drawer.check(text)


@pytest.mark.parametrize("direction", FLOW_FONTS)
def test_flowchart_lines(page, direction):
    drawer = Drawer(page, FLOW_FONTS[direction])
    for path in sorted((ROOT / "examples").glob("*.mmd")):
        source = path.read_text(encoding="utf-8")
        if "\nflowchart " in source:
            drawer.check(padded_flow(compile_source(source)))
    rng = random.Random(46)
    for _ in range(12):
        nodes = random_nodes(rng)
        if any(node.edges for node in nodes):
            drawer.check(padded_flow(encode_flow(nodes)))


@pytest.mark.parametrize("direction", STATE_FONTS)
def test_state_diagram_lines(page, direction):
    drawer = Drawer(page, STATE_FONTS[direction])
    for path in sorted((ROOT / "examples").glob("*.mmd")):
        source = path.read_text(encoding="utf-8")
        if "\nstateDiagram-v2" in source:
            source = re.sub(r" +direction \w+\n", "", source).replace(
                "stateDiagram-v2", f"stateDiagram-v2\n  direction {direction.replace('TD', 'TB')}")
            drawer.check(padded_flow(compile_source(source)))
    shapes, rng = state_shapes(direction in ("TD", "BT")), random.Random(48)
    for _ in range(12):
        nodes = random_states(rng, shapes)
        if any(node.edges for node in nodes):
            drawer.check(padded_flow(encode_flow(nodes, shapes)))


def test_class_diagram_lines(page):
    drawer = Drawer(page, FONT_CLASS)
    rng = random.Random(49)
    sources = [(ROOT / "examples" / name).read_text(encoding="utf-8")
               for name in ("shapes-classes.mmd", "library-classes.mmd")]
    sources += [source for source, _, _ in (random_classes(rng) for _ in range(20)) if call("error", source) is None]
    for source in sources:
        drawer.check(padded(compile_source(source)))


def test_sequence_lines(page):
    drawer = Drawer(page, SEQ_FONT, ink=232)  # lifelines are pale
    drawer.check(compile_source((ROOT / "examples" / "login-sequence.mmd").read_text(encoding="utf-8")))
    rng = random.Random(47)
    for _ in range(12):
        drawer.check(encode_sequence(random_diagram(rng)))
    # The most glyphs for the least text: Chromium limits its shaping work by the length.
    for row in ("A->A:x;", "^A:x;", "{loop AH:;};"):
        drawer.check("#;" + row * (40 // row.count(";")) + "=a;" * 8 + ".")
