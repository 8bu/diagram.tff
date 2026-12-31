"""Write the playground, a static page: `build/index.html`, beside its scripts, the fonts and Basecoat.

    uv run -m web.playground    # after a change to the page, the examples or dsl.js

`uv run -m fontc.build` does it too.
"""
import html
import json
import shutil
import subprocess
from pathlib import Path

from fontc.core import ICONS

ROOT = Path(__file__).parent.parent
OUT = ROOT / "build"
VENDOR = ROOT / "web" / "vendor"  # written by scripts/vendor-ui.sh
FONTS = {"erDiagram": "erDiagram.woff2", "erDiagram LR": "erDiagram-lr.woff2", "flowchart": "flowchart.woff2",
         "flowchart BT": "flowchart-bt.woff2", "flowchart LR": "flowchart-lr.woff2",
         "flowchart RL": "flowchart-rl.woff2", "stateDiagram": "stateDiagram.woff2",
         "stateDiagram BT": "stateDiagram-bt.woff2", "stateDiagram LR": "stateDiagram-lr.woff2",
         "stateDiagram RL": "stateDiagram-rl.woff2", "sequenceDiagram": "sequenceDiagram.woff2",
         "classDiagram": "classDiagram.woff2"}  # as `FILES` in dsl.js


def cdn(root=ROOT):
    """Where jsDelivr serves the fonts of this checkout, "" if they are not published:
    `scripts/publish.sh` made no tag for this version, or a font or the compiler changed since."""
    version = json.loads((root / "package.json").read_text(encoding="utf-8"))["version"]
    tag = f"dist-v{version}"
    ran = lambda *args: subprocess.run(["git", *args], cwd=root, capture_output=True).returncode == 0
    published = ran("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}") and ran(
        "diff", "--quiet", f"v{version}", "--", "src/dsl.js", "fontc", "assets/*.ttf",
        ":!fontc/jsdsl.py")
    return f"https://cdn.jsdelivr.net/gh/8bu/diagram.tff@{tag}/dist/" if published else ""


def write_playground():
    """The bundled sources go into the page, one `<template>` each. A source's
    first two lines are `%%` comments: its title and its description in the gallery."""
    templates = []
    for path in sorted((ROOT / "examples").glob("*.mmd")):
        source = path.read_text(encoding="utf-8")
        title, note = (line.removeprefix("%%").strip() for line in source.split("\n")[:2])
        templates.append(f'<template data-example="{html.escape(path.stem)}" data-title="{html.escape(title)}" '
                         f'data-note="{html.escape(note)}">{html.escape(source)}</template>')
    fonts = {name: (OUT / name).stat().st_size for file in FONTS.values()
             for name in (file, file.removesuffix(".woff2") + "-webkit.woff2")}
    # WebKit alone loads the fonts with a version 0 colour table: see `color_table` in fontc/core.py.
    webkit = "\n".join(f'@font-face {{ font-family: "{family}"; src: url({file.removesuffix(".woff2")}-webkit.woff2) '
                       'format("woff2"); font-display: block; }' for family, file in FONTS.items())
    page = (ROOT / "web" / "playground.html").read_text(encoding="utf-8")
    page = page.replace("/*webkit*/", webkit)
    page = page.replace("<!--icons-->", ICONS).replace("<!--examples-->", "\n".join(templates)).replace("/*fonts*/", json.dumps(fonts))
    page = page.replace("/*cdn*/", json.dumps(cdn()))
    (OUT / "index.html").write_text(page, encoding="utf-8")
    for file in (ROOT / "src" / "dsl.js", ROOT / "web" / "highlight.js", ROOT / "assets" / "OFL.txt", ROOT / "assets" / "wordmark.png",
                 *(ROOT / "assets" / name for name in ("favicon.svg", "favicon-32.png", "apple-touch-icon.png")),
                 *VENDOR.glob("*/*")):
        shutil.copyfile(file, OUT / file.name)
    shutil.copyfile(ROOT / "LICENSE", OUT / "MIT.txt")  # a .txt name, so a browser shows it


if __name__ == "__main__":
    write_playground()
    print(OUT / "index.html")
