"""`build/` holds the whole playground: the page, the compiler, the fonts and Basecoat.
Run `uv run -m fontc.build` first."""
import json
import re
import subprocess
from pathlib import Path

from web.playground import cdn

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build"


def test_build_holds_all_the_page_loads():
    page = (BUILD / "index.html").read_text(encoding="utf-8")
    for name in sorted((ROOT / "examples").glob("*.mmd")):
        title, note = name.read_text(encoding="utf-8").split("\n")[:2]  # its gallery card
        assert title.startswith("%% ") and note.startswith("%% ")
        assert f'data-example="{name.stem}"' in page
    loaded = re.findall(r'url\(([^)]+)\)|from "\./([^"]+)"|<(?:link [^>]*href|script [^>]*src)="([^"]+)"', page)
    assert {"".join(found) for found in loaded} == {"erDiagram.woff2", "erDiagram-lr.woff2", "flowchart.woff2",
                                                    "flowchart-bt.woff2", "flowchart-lr.woff2", "flowchart-rl.woff2",
                                                    "stateDiagram.woff2", "stateDiagram-bt.woff2",
                                                    "stateDiagram-lr.woff2", "stateDiagram-rl.woff2",
                                                    "sequenceDiagram.woff2", "classDiagram.woff2", "dsl.js",
                                                    "highlight.js", "GeistMono-Regular.woff2",
                                                    "basecoat.css", "basecoat.min.js", "tabs.min.js",
                                                    "favicon.svg", "favicon-32.png", "apple-touch-icon.png",
                                                    "erDiagram-webkit.woff2", "erDiagram-lr-webkit.woff2",
                                                    "flowchart-webkit.woff2", "flowchart-bt-webkit.woff2",
                                                    "flowchart-lr-webkit.woff2", "flowchart-rl-webkit.woff2",
                                                    "stateDiagram-webkit.woff2", "stateDiagram-bt-webkit.woff2",
                                                    "stateDiagram-lr-webkit.woff2", "stateDiagram-rl-webkit.woff2",
                                                    "sequenceDiagram-webkit.woff2", "classDiagram-webkit.woff2"}
    assert all((BUILD / "".join(found)).is_file() for found in loaded)
    assert (BUILD / "dsl.js").read_bytes() == (ROOT / "src" / "dsl.js").read_bytes()


def test_css_names_the_cdn_only_for_published_fonts(tmp_path):
    git = lambda *args: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path,
                                       check=True, capture_output=True)
    (tmp_path / "package.json").write_text(json.dumps({"version": "1.2.3"}))
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "dsl.js").write_text("one")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "release")
    git("tag", "v1.2.3")
    assert cdn(tmp_path) == ""  # released, not published
    git("tag", "dist-v1.2.3")
    assert cdn(tmp_path) == "https://cdn.jsdelivr.net/gh/8bu/diagram.tff@dist-v1.2.3/dist/"
    (tmp_path / "src" / "dsl.js").write_text("two")
    assert cdn(tmp_path) == ""  # its strings may need other fonts
