"""The copied text in a page of its own: its height, its padding, and that the
text, the CSS and the font file the playground hands out draw what it shows.

Run `uv run -m fontc.build` and, once, `uv run playwright install chromium webkit` first.
"""
import base64
import functools
import html
import http.server
import random
import shutil
import threading

import pytest
from playwright.sync_api import sync_playwright

from fontc.jsdsl import call, compile_source, padded
from web.playground import FONTS, OUT, ROOT
from fontc.schema import LETTERS, Field, encode
from test_font import ID, table

# The box of the pixels that are not white, and the share of them that a second
# image has no such pixel for, one pixel around: the two place a diagram at other
# fractions of a pixel, which moves the edges of a thin line.
COMPARE = """async ([first, second]) => {
    const read = async data => {
        const image = new Image();
        image.src = 'data:image/png;base64,' + data;
        await image.decode();
        const canvas = new OffscreenCanvas(image.width, image.height);
        const pen = canvas.getContext('2d');
        pen.drawImage(image, 0, 0);
        const {data: pixels} = pen.getImageData(0, 0, image.width, image.height);
        const dark = (x, y) => Math.min(...pixels.subarray(4 * (y * image.width + x), 4 * (y * image.width + x) + 3)) < 250;
        let left = image.width, top = image.height, right = 0, bottom = 0;
        for (let y = 0; y < image.height; y++) {
            for (let x = 0; x < image.width; x++) {
                if (!dark(x, y)) continue;
                left = Math.min(left, x), top = Math.min(top, y);
                right = Math.max(right, x + 1), bottom = Math.max(bottom, y + 1);
            }
        }
        return {dark, left, top, width: right - left, height: bottom - top, bottom};
    };
    const a = await read(first);
    if (!second) return {width: a.width, height: a.height, right: a.left + a.width, bottom: a.bottom};
    const b = await read(second);
    let differ = 0, inked = 0;
    const near = (image, x, y) => [-1, 0, 1].some(dy => [-1, 0, 1].some(dx =>
        image.dark(image.left + x + dx, image.top + y + dy)));
    for (let y = 0; y < Math.min(a.height, b.height); y++) {
        for (let x = 0; x < Math.min(a.width, b.width); x++) {
            const one = a.dark(a.left + x, a.top + y), other = b.dark(b.left + x, b.top + y);
            inked += one || other;
            differ += one && !near(b, x, y) || other && !near(a, x, y);
        }
    }
    return {sizes: [a.width, a.height, b.width, b.height], differ: differ / inked};
}"""


@pytest.fixture(scope="module")
def playwright():
    with sync_playwright() as playwright:
        yield playwright


@pytest.fixture(scope="module")
def browser(playwright):
    browser = playwright.chromium.launch()
    yield browser
    browser.close()


def stress_sources():
    """Tall diagrams of each kind."""
    tables = "".join(f"  t{n} {{\n    int id PK\n" + "".join(f"    int f{f}\n" for f in range(5)) + "  }\n"
                     for n in range(6))
    chain = "".join(f"  t{n} ||--o{{ t{n + 1} : a\n" for n in range(5)) + "  t0 ||--o{ t5 : skips\n"
    yield "erDiagram\n" + tables + chain
    yield "erDiagram\n  direction LR\n" + tables + "".join(f"  t0 ||--o{{ t{n} : a\n" for n in range(1, 6))
    for way in ("TD", "BT", "LR", "RL"):
        yield f"flowchart {way}\n" + "".join(f"  a --> b{n}\n" for n in range(9)) + "  b0 --> c --> d\n"
        # Edges that skip ranks, down the side channels.
        yield f"flowchart {way}\n  a-->b-->c-->d-->e-->f\n  a-->c\n  a-->d\n  a-->e\n  b-->d\n  b-->f\n  c-->f\n"
    yield "sequenceDiagram\n" + "  A->>B: hi\n" * 38 + "  B->>B: self\n"


def test_the_text_is_as_tall_as_its_diagram(browser):
    page = browser.new_page(viewport={"width": 6000, "height": 600})
    sources = [path.read_text(encoding="utf-8") for path in sorted((ROOT / "examples").glob("*.mmd"))]
    for source in [*sources, *stress_sources()]:
        answer = call("compiled", source)
        data = base64.b64encode((OUT / FONTS[answer["font"]]).read_bytes()).decode()
        style = call("css", [answer["font"], f"data:font/woff2;base64,{data}"])
        name = style.split('class="')[1].split('"')[0]
        page.set_content(f'<style>{style}body, pre {{ margin: 0 }}</style>'
                         f'<pre class="{name}">{html.escape(answer["text"])}</pre>')
        page.evaluate("document.fonts.ready")
        height = page.evaluate("document.querySelector('pre').offsetHeight")
        assert height == 64 * (answer["text"].count("\n") + 1), (source[:80], height)
        shot = page.screenshot(full_page=True, clip={"x": 0, "y": 0, "width": 6000, "height": height + 200})
        ink = page.evaluate(COMPARE, [base64.b64encode(shot).decode(), None])["bottom"]
        # All the ink is inside the element, and less than a line and a rank's gap is left under it.
        assert height - 96 <= ink <= height, (source[:80], ink, height)
    page.close()


def at_limit_schema(rng):
    """Sixteen tables of long names, types and comments: the most shaping work."""
    word = lambda n: "".join(rng.choice("imWMễB_") for _ in range(n))
    tables = [table(ID, name=word(32))]
    for i in range(1, len(LETTERS)):
        fields = [Field(word(32), word(24), False, comment=word(32)) for _ in range(10)]
        fields.append(Field("", "", ref=(rng.randrange(i), 0), label=word(4)))
        tables.append(table(*fields, name=word(32)))
    return encode(tables)


def test_padding_is_enough(browser):
    """A drawing with `padding` is the drawing with far more of it."""
    page = browser.new_page()
    page.evaluate("""async font => {
        const face = new FontFace('P', `url(data:font/woff2;base64,${font})`);
        document.fonts.add(await face.load());
    }""", base64.b64encode((OUT / FONTS["erDiagram"]).read_bytes()).decode())
    rng = random.Random(85)
    small = [padded(compile_source(path.read_text(encoding="utf-8")))
             for path in sorted((ROOT / "examples").glob("*.mmd")) if "erDiagram" in path.read_text(encoding="utf-8")
             and "direction LR" not in path.read_text(encoding="utf-8")]
    for text in [*small, padded(at_limit_schema(rng)), padded(at_limit_schema(rng))]:
        same = page.evaluate("""text => {
            const canvas = document.createElement('canvas');
            const pen = canvas.getContext('2d');
            const draw = text => {
                canvas.width = canvas.height = 2000;
                pen.font = '12px P';
                pen.fontKerning = 'normal';
                pen.fillText(text, 20, 30);
                return canvas.toDataURL();
            };
            return draw(text) === draw(text + '\\u200b'.repeat(40000));
        }""", text)
        assert same, (len(text), text[:80])
    page.close()


@pytest.fixture(scope="module")
def playground():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
    handler.log_message = lambda *args: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.mark.parametrize("example", ["ecommerce", "saas-lr", "checkout", "delivery-pipeline", "login-sequence"])
def test_pasted_text_looks_like_the_preview(browser, playground, tmp_path, example):
    context = browser.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page = context.new_page()
    page.goto(playground)
    page.click("#pick")
    page.click(f'[data-example="{example}"].card')
    page.wait_for_function("name => document.querySelector('#chosen') && !document.querySelector('#copy').disabled",
                           arg=example)
    page.wait_for_timeout(500)
    copied = {}
    for button in ("#copy", "#style"):
        page.click(button)
        copied[button] = page.evaluate("navigator.clipboard.readText()")
    with page.expect_download() as download:
        page.click("#download")
    font = download.value.suggested_filename
    download.value.save_as(tmp_path / font)
    assert f'url("{font}")' in copied["#style"]
    name = copied["#style"].split('class="')[1].split('"')[0]

    # The preview, on plain white, at the size it chose.
    page.add_style_tag(content="#preview { background: #fff !important } #font, #credits { display: none !important }")
    size = page.evaluate("parseFloat(getComputedStyle(document.querySelector('#diagram')).fontSize)")
    preview = page.locator("#sheet").screenshot()

    blank = context.new_page()
    (tmp_path / "blank.html").write_text(
        f'<!doctype html><meta charset="utf-8"><style>{copied["#style"]}</style>'
        f'<pre class="{name}">{html.escape(copied["#copy"])}</pre>', encoding="utf-8")
    blank.set_viewport_size({"width": 4000, "height": 1000})
    blank.goto((tmp_path / "blank.html").as_uri())
    blank.add_style_tag(content=f".{name} {{ font-size: {size}px }}")
    blank.evaluate("document.fonts.ready")
    pasted = blank.screenshot(full_page=True)
    found = blank.evaluate(COMPARE, [base64.b64encode(preview).decode(), base64.b64encode(pasted).decode()])
    width, height, other_width, other_height = found["sizes"]
    assert abs(width - other_width) <= 2 and abs(height - other_height) <= 2, found
    assert found["differ"] < 0.05, found
    context.close()


# Charts without a link, which Chromium once left undrawn, and linked ones whose
# labels hold every place a browser may break a line, which WebKit once mismeasured.
UNLINKED = ["flowchart TD\n  A[Start]", "flowchart LR\n  A[Start]\n  B[Finish]",
            "flowchart RL\n" + "".join(f"  n{n}[Node {n}]\n" for n in range(24)),
            "flowchart BT\n" + "".join(f"  n{n}{{Node {n}}}\n" for n in range(24)),
            "erDiagram\n  a\n  b",
            "erDiagram\n" + "".join(f"  t{n} {{\n" + "".join(f"    int a_long_field_name{f}\n" for f in range(12)) + "  }\n" for n in range(16)),
            "erDiagram\n  direction LR\n  a\n  b",
            "stateDiagram-v2\n  Idle", "stateDiagram-v2\n  direction LR\n  Idle\n  Busy",
            "sequenceDiagram\n  participant A\n  actor B",
            "sequenceDiagram\n" + "".join(f"  participant p{n}\n" for n in range(8))]
LINKED = ["flowchart LR\n  A --> B", "flowchart TD\n  A --> B",
          "stateDiagram-v2\n  direction LR\n  [*] --> Idle\n  Idle --> Busy : go-now?",
          'flowchart LR\n  A[One two] -.->|a-b c?| C["x/y! (z) q? [1] |a|"]\n  A ==> C',
          'erDiagram\n  a["Shop (x) - y?"] {\n    int id PK "a/b c!"\n  }\n  a ||--o{ b : "has a-b?"',
          "sequenceDiagram\n  A->>B: a-b? (c) |d| x/y!\n  Note over A: )[ }{ -?\n  B-->>A: Đặng - ệ?"]


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_a_page_draws_and_measures_every_diagram(playwright, engine):
    """Text in the DOM: it paints ink, and the page is wide enough to scroll to all of it."""
    examples = [path.read_text(encoding="utf-8") for path in sorted((ROOT / "examples").glob("*.mmd"))]
    browser = getattr(playwright, engine).launch()
    page = browser.new_page(viewport={"width": 400, "height": 300})
    for source in [*UNLINKED, *LINKED, *examples]:
        answer = call("compiled", source)
        data = base64.b64encode((OUT / FONTS[answer["font"]]).read_bytes()).decode()
        style = call("css", [answer["font"], f"data:font/woff2;base64,{data}"])
        name = style.split('class="')[1].split('"')[0]
        page.set_content(f'<style>{style}body, pre {{ margin: 0 }} pre {{ width: max-content }}</style>'
                         f'<pre class="{name}">{html.escape(answer["text"])}</pre>')
        page.evaluate("document.fonts.ready")
        width, shaped, scroll = page.evaluate("""() => {
            const pre = document.querySelector('pre'), range = new Range();
            range.selectNodeContents(pre);
            const pen = document.createElement('canvas').getContext('2d');
            pen.font = `64px "${getComputedStyle(pre).fontFamily.replaceAll('"', '')}"`;
            pen.fontKerning = 'normal';
            return [range.getBoundingClientRect().width,
                    Math.max(...pre.textContent.split('\\n').map(line => pen.measureText(line).width)),
                    document.documentElement.scrollWidth];
        }""")
        assert width == pytest.approx(shaped, abs=1), (source[:80], width, shaped)
        assert scroll >= width - 1, (source[:80], scroll, width)
        shot = page.screenshot(full_page=True)
        ink = page.evaluate(COMPARE, [base64.b64encode(shot).decode(), None])
        # A box is at least 32 px wide and 8 high at this size; a failed shaping leaves a speck.
        assert ink["width"] >= 32 and ink["height"] >= 8, (source[:80], ink)
        assert ink["right"] <= width + 2, (source[:80], ink, width)
    browser.close()


# Three branches from one node that join again, with line breaks and edge labels.
FAN_IN = """flowchart TD
    N["Your note"]
    N -->|VI| VM["Model:<br/>type, target"]
    N -->|VI| VP["Rule parser:<br/>value"]
    N -->|EN| EM["Model:<br/>type, target, value"]
    VM --> VS["Word snap:<br/>target"]
    EM --> ES["Word snap:<br/>target, value"]
    VS --> R["type, target, value"]
    VP --> R
    ES --> R
"""


def test_the_webkit_workaround_draws_the_diagram(playwright):
    """`docs/webkit-canvas.js` paints what page text shows where page text is right.

    A WebKit window drops the fonts' y offsets in page text; Playwright's headless
    WebKit does not, so here the text is the reference.
    """
    answer = call("compiled", FAN_IN)
    data = base64.b64encode((OUT / FONTS[answer["font"]]).read_bytes()).decode()
    style = call("css", [answer["font"], f"data:font/woff2;base64,{data}"])
    name = style.split('class="')[1].split('"')[0]
    browser = playwright.webkit.launch()
    page = browser.new_page(viewport={"width": 2200, "height": 600})
    page.set_content(f'<style>{style}body, pre {{ margin: 0 }}</style>'
                     f'<pre class="{name}">{html.escape(answer["text"])}</pre>')
    page.evaluate("document.fonts.ready")
    text = base64.b64encode(page.screenshot(full_page=True)).decode()
    script = (ROOT / "docs" / "webkit-canvas.js").read_text(encoding="utf-8")
    page.add_script_tag(type="module", content=script + "\ndrawInWebKit(document.querySelector('pre'));")
    page.wait_for_selector("canvas")
    canvas = base64.b64encode(page.screenshot(full_page=True)).decode()
    found = page.evaluate(COMPARE, [text, canvas])
    width, height, other_width, other_height = found["sizes"]
    assert abs(width - other_width) <= 2 and abs(height - other_height) <= 2, found
    assert found["differ"] < 0.05, found
    browser.close()
