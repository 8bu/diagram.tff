"""The source editor of the playground: a textarea over a coloured copy of its text.
Run `uv run -m fontc.build` and, once, `uv run playwright install chromium webkit` first.
"""
import base64

import pytest

from test_text import COMPARE, playground, playwright  # noqa: F401  (fixtures)

# Long lines all the way down, so that no scroll position is blank.
LONG = "flowchart LR\n" + "".join(f'  n{n}["Đường đi {n}"] -->|yes| m{n}{{ok?}}:::red\n  %% {"rất dài " * 30}\n'
                                  for n in range(30))


@pytest.fixture(params=["chromium", "webkit"])
def page(request, playwright, playground):  # noqa: F811
    browser = getattr(playwright, request.param).launch()
    page = browser.new_page(viewport={"width": 1200, "height": 700})
    page.goto(playground)
    page.wait_for_function("!document.querySelector('#copy').disabled")
    yield page
    browser.close()


def write(page, text, start, end=None):
    # Not typed: the edits under test are all that undo takes back.
    page.eval_on_selector("#source", """(source, [text, a, b]) => {
        source.value = text;
        source.dispatchEvent(new Event('input'));
        source.focus();
        source.setSelectionRange(a, b);
    }""", [text, start, start if end is None else end])


def read(page):
    """The text, the selection, and whether the coloured copy holds the same text."""
    return tuple(page.eval_on_selector("#source", """source => [source.value, source.selectionStart,
        source.selectionEnd, document.querySelector('#highlight').textContent === source.value + '\\n']"""))


def test_tab_indents_and_outdents_the_lines(page):
    write(page, "a\n  b\nc", 4)
    page.keyboard.press("Tab")
    assert read(page) == ("a\n    b\nc", 6, 6, True)
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Shift+Tab")  # nothing left to take
    assert read(page) == ("a\nb\nc", 2, 2, True)
    # A selection that ends at the start of a line leaves that line.
    write(page, "a\nb\nc", 0, 4)
    page.keyboard.press("Tab")
    assert read(page) == ("  a\n  b\nc", 0, 8, True)


def test_enter_keeps_the_indent_and_adds_one_after_a_brace(page):
    write(page, "erDiagram\n  a {", 15)
    page.keyboard.press("Enter")
    page.keyboard.type("int id")
    page.keyboard.press("Enter")
    assert read(page) == ("erDiagram\n  a {\n    int id\n    ", 31, 31, True)


def test_mod_slash_toggles_comments(page):
    write(page, "flowchart TD\n  a\n\n    b", 13, 23)
    page.keyboard.press("ControlOrMeta+/")
    assert read(page)[0] == "flowchart TD\n  %% a\n\n  %%   b"
    page.keyboard.press("ControlOrMeta+/")
    assert read(page)[0] == "flowchart TD\n  a\n\n    b"


def test_undo_and_redo_take_back_the_edits(page):
    write(page, "a\nb", 0, 3)
    for key in ("Tab", "ControlOrMeta+/", "Shift+Tab"):
        page.keyboard.press(key)
    edited = read(page)[0]
    assert edited == "%% a\n%% b"
    # WebKit takes back a run of edits in one step, as it does typed text; Chromium one at a time.
    for keys, expected in (("ControlOrMeta+z", "a\nb"), ("ControlOrMeta+Shift+z", edited)):
        for _ in range(3):
            page.keyboard.press(keys)
        assert read(page)[::3] == (expected, True), keys


def test_escape_then_tab_leaves_the_editor(page):
    focused = "document.activeElement.id"
    for keys in (("Escape", "Tab"), ("Escape", "Shift+Tab")):
        write(page, "a", 1)
        for key in keys:
            page.keyboard.press(key)
        assert page.evaluate(focused) != "source" and read(page)[0] == "a", keys
    # A key between them brings indenting back.
    write(page, "a", 1)
    for key in ("Escape", "ArrowLeft", "Tab"):
        page.keyboard.press(key)
    assert page.evaluate(focused) == "source" and read(page)[0] == "  a"


def test_colours_lie_under_the_text(page):
    """The coloured copy, all black, paints the pixels that the textarea's own text would, also scrolled."""
    page.fill("#source", LONG)
    page.evaluate("document.fonts.ready")
    page.add_style_tag(content="""#gutter, #hint, #band, #lens, #error { visibility: hidden }
        #highlight * { color: #000 !important } textarea { caret-color: transparent; outline: 0 !important }
        body.plain textarea { color: #000 } body.plain #highlight { visibility: hidden }""")
    for left, top in ((0, 0), (333, 207), (100000, 100000)):
        page.eval_on_selector("#source", "(source, [x, y]) => { source.blur(); source.scrollTo(x, y) }", [left, top])
        page.wait_for_timeout(100)
        shots = []
        for plain in (False, True):
            page.evaluate("plain => document.body.classList.toggle('plain', plain)", plain)
            shots.append(base64.b64encode(page.locator("#code").screenshot()).decode())
        found = page.evaluate(COMPARE, shots)
        assert found["differ"] < 0.02, ((left, top), found)
