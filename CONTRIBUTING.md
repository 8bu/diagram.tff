# Contributing

## Set up and check

You need [uv](https://docs.astral.sh/uv/) and Node 22.3 or later.

```sh
uv run playwright install chromium webkit    # once
uv run build.py
uv run pytest -q
```

Run the check before you send a change. The tests read the built fonts, so build again after a change to the Python files.

## Where things are

| Path | Role |
|---|---|
| `dsl.js` | Mermaid compiler and table order |
| `cli.js` | command line |
| `build.py`, `core.py` | build entry point, glyphs and font writer |
| `erd_tb.py`, `erd_lr.py`, `geometry.py` | entity relationship fonts |
| `notation.py` | what those layouts draw: entity relationship or class diagrams |
| `flow_build.py`, `flow_geometry.py` | flowchart and state diagram fonts |
| `seq_build.py`, `seq_geometry.py` | sequence diagram font |
| `schema.py`, `flow_schema.py`, `seq_schema.py` | string grammar and limits |
| `playground.html`, `playground.py` | playground |
| `scripts/vendor-ui.sh` | writes `vendor/basecoat/` |
| `scripts/publish.sh` | publishes a release: files and CDN ref |

## Rules

- The fonts do all the layout. A diagram must display without JavaScript.
- The limits are in `dsl.js` and in the schema files; change both. A test compares them.
- `golden.json` holds hashes of compiler output for the sources in `dsl.cases.js`. A change to the output fails `dsl.test.js`; update the hashes only when the change is intended.
- Commit subjects are `<type>: <lowercase imperative>` (`feat`, `fix`, `refactor`, `docs`, `test`, `chore`). Use `feat` and `fix` only for changes that users see.
- Do not edit `CHANGELOG.md`: release-please writes it from `feat` and `fix` subjects.

## Font traps

- Chromium paints a glyph wider than 256 px after the smaller ones. Split an opaque fill under text into tiles narrower than 1170 font units.
- HarfBuzz does not reliably chain mark-to-mark through the extra glyphs of a multiple substitution. Attach everything to the first one.
- JetBrains Mono uses composite glyphs: draw them through `DecomposingRecordingPen`.
- Every glyph in a lookup's input or context must be in its mark filtering set, or the lookup skips it.
- The HarfBuzz tests do not catch paint-order bugs. Look at your change in a browser at a large font size.
