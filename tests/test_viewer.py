"""`src/viewer.js`: the pan and zoom box, and the canvas it draws in WebKit.
Run `uv run -m fontc.build` and, once, `uv run playwright install chromium webkit` first.
"""
import base64
import html

import pytest

from fontc.jsdsl import call
from web.playground import FONTS, OUT, ROOT
from test_text import COMPARE, playwright  # noqa: F401  (a fixture)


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


def diagram():
    """The <style> and the <pre> of a flowchart, its font inside."""
    answer = call("compiled", FAN_IN)
    data = base64.b64encode((OUT / FONTS[answer["font"]]).read_bytes()).decode()
    style = call("css", [answer["font"], f"data:font/woff2;base64,{data}"])
    name = style.split('class="')[1].split('"')[0]
    return f'<style>{style}body, pre {{ margin: 0 }}</style><pre class="{name}">{html.escape(answer["text"])}</pre>'


def add_viewer(page, call_it):
    script = (ROOT / "src" / "viewer.js").read_text(encoding="utf-8")
    page.add_script_tag(type="module", content=f"{script}\n{call_it}(document.querySelector('pre'));")


def test_the_webkit_workaround_draws_the_diagram(playwright):
    """`drawInWebKit` paints what page text shows where page text is right.

    A WebKit window drops the fonts' y offsets in page text; Playwright's headless
    WebKit does not, so here the text is the reference.
    """
    browser = playwright.webkit.launch()
    page = browser.new_page(viewport={"width": 2200, "height": 600})
    page.set_content(diagram())
    page.evaluate("document.fonts.ready")
    text = base64.b64encode(page.screenshot(full_page=True)).decode()
    add_viewer(page, "drawInWebKit")
    page.wait_for_selector("canvas")
    canvas = base64.b64encode(page.screenshot(full_page=True)).decode()
    found = page.evaluate(COMPARE, [text, canvas])
    width, height, other_width, other_height = found["sizes"]
    assert abs(width - other_width) <= 2 and abs(height - other_height) <= 2, found
    assert found["differ"] < 0.05, found
    browser.close()


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_the_viewer_fits_and_zooms(playwright, engine):
    """A diagram wider than its box starts whole in it; the keys zoom it and fit it again."""
    browser = getattr(playwright, engine).launch()
    page = browser.new_page(viewport={"width": 280, "height": 800})
    page.set_content(diagram())
    add_viewer(page, "viewer")
    view = page.locator(".diagram-viewer-view")
    view.wait_for()
    spare = "v => [v.scrollWidth - v.clientWidth, v.firstChild.offsetWidth / v.clientWidth]"
    overflow, share = view.evaluate(spare)
    assert overflow == 0 and share > 0.98
    view.focus()
    for _ in range(3):
        page.keyboard.press("+")
    assert view.evaluate(spare)[0] > 100
    page.keyboard.press("0")
    assert view.evaluate(spare) == [overflow, share]
    browser.close()
