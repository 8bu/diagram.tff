# Contributing

## Development

You need [uv](https://docs.astral.sh/uv/) (it can install Python 3.13) and Node 22.3 or later.

```sh
git clone https://github.com/8bu/diagram.tff.git
cd diagram.tff
uv run playwright install chromium firefox webkit    # once, for the tests
uv run -m fontc.build     # all fonts, demo pages and the playground, in build/; about 2 minutes
uv run pytest -q          # also runs the Node tests
python3 -m http.server -d build --bind 127.0.0.1 8765    # the playground, at http://localhost:8765/
```

Run the tests before you send a change. They read the built fonts, so build again after a change to the Python files. After a change to the playground page or `src/dsl.js` only, `uv run -m web.playground` rebuilds the page.

`build/` holds, for each font, a `.ttf`, a `.woff2` and a demo page with the font inside and no JavaScript (`erDiagram.html`, `flowchart.html`, `sequenceDiagram.html`, `stateDiagram.html` and the others). `index.html` is the playground, which runs `dsl.js` and its interface scripts.

## Where things are

| Path | Role |
|---|---|
| `src/dsl.js` | Mermaid compiler and table order |
| `src/cli.js` | command line |
| `src/viewer.js` | pan and zoom box for pages, and the canvas for WebKit |
| `fontc/build.py`, `fontc/core.py` | build entry point, glyphs and font writer |
| `fontc/erd_tb.py`, `fontc/erd_lr.py`, `fontc/geometry.py` | entity relationship fonts |
| `fontc/notation.py` | what those layouts draw: entity relationship or class diagrams |
| `fontc/flow_build.py`, `fontc/flow_geometry.py` | flowchart and state diagram fonts |
| `fontc/seq_build.py`, `fontc/seq_geometry.py` | sequence diagram font |
| `fontc/schema.py`, `fontc/flow_schema.py`, `fontc/seq_schema.py` | string grammar and limits |
| `fontc/jsdsl.py` | runs `src/dsl.js` for the build and the tests |
| `web/playground.html`, `web/playground.py` | playground |
| `web/highlight.js` | colours of the playground editor |
| `tests/` | Python and Node tests |
| `examples/` | example sources, also the playground gallery |
| `scripts/vendor-ui.sh` | writes `web/vendor/` |
| `scripts/release.sh` | deprecated (CI does it): opens the release pull request; creates the tag and GitHub Release |
| `scripts/publish.sh` | publishes a release: files, CDN ref and npm package |

## Rules

- The fonts do all the layout. A diagram must display without JavaScript.
- The limits are in `src/dsl.js` and in the schema files; change both. A test compares them.
- `tests/golden.json` holds hashes of compiler output for the sources in `tests/dsl.cases.js`. A change to the output fails `tests/dsl.test.js`; update the hashes only when the change is intended.
- Commit subjects are `<type>: <lowercase imperative>` (`feat`, `fix`, `refactor`, `docs`, `test`, `chore`). Use `feat` and `fix` only for changes that users see.
- Do not edit `CHANGELOG.md`: release-please writes it from `feat` and `fix` subjects.

## Font traps

- Chromium paints a glyph wider than 256 px after the smaller ones. Split an opaque fill under text into tiles narrower than 1170 font units.
- HarfBuzz does not reliably chain mark-to-mark through the extra glyphs of a multiple substitution. Attach everything to the first one.
- JetBrains Mono uses composite glyphs: draw them through `DecomposingRecordingPen`.
- Every glyph in a lookup's input or context must be in its mark filtering set, or the lookup skips it.
- The HarfBuzz tests do not catch paint-order bugs. Look at your change in a browser at a large font size.
