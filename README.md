# <img src="assets/wordmark.png" alt="diagram.tff" width="320">

<!-- The stars badge resolves only after the repository is public. -->
[![GitHub repository](https://img.shields.io/badge/GitHub-8bu%2Fdiagram.tff-181717?logo=github)](https://github.com/8bu/diagram.tff)
[![GitHub stars](https://img.shields.io/github/stars/8bu/diagram.tff)](https://github.com/8bu/diagram.tff/stargazers)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)
[![Fonts: OFL 1.1](https://img.shields.io/badge/fonts-OFL%201.1-blue)](assets/OFL.txt)
[![Mermaid-compatible](https://img.shields.io/badge/Mermaid-compatible-ff3670?logo=mermaid&logoColor=white)](https://mermaid.js.org)
[![By 8bu.dev](https://img.shields.io/badge/by-8bu.dev-18181b)](https://8bu.dev)

Mermaid-compatible diagrams, drawn by a font.

A small compiler, `src/dsl.js`, turns a subset of Mermaid into a string. A font built by this repository draws that string as an entity relationship diagram, a flowchart, a sequence diagram, a state diagram or a class diagram. The page that shows it needs no JavaScript, SVG or layout engine.

Both pictures below are text in a web page, drawn by these fonts:

<img src="assets/readme-erd.png" alt="Entity relationship diagram of an online shop, drawn by the erDiagram font" width="456">

<img src="assets/readme-sequence.png" alt="Sequence diagram of a sign-in, drawn by the sequenceDiagram font" width="620">

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it can install Python 3.13) and Node 22.3 or later.

```sh
git clone https://github.com/8bu/diagram.tff.git
cd diagram.tff
uv run -m fontc.build   # builds the fonts and the playground in build/; about 2 minutes
python3 -m http.server -d build --bind 127.0.0.1 8765
```

Open <http://localhost:8765/>. Then:

1. Write Mermaid in the editor.
2. Press **Copy text** to copy the string.
3. Press **Font** to download the font file it needs, and **CSS** to copy the style.
4. Paste the string into an element with the class from that CSS.

For a flowchart, the CSS and the element are:

```html
<style>
@font-face { font-family: "flowchart"; src: url("flowchart.woff2") format("woff2"); font-display: block; }
.diagram-flow { font: 64px/normal "flowchart"; font-kerning: normal; letter-spacing: normal; text-transform: none;
  white-space: pre; word-break: keep-all; color: #28253D; }
</style>
<pre class="diagram-flow">the copied string</pre>
```

Change the `font-size` to scale the diagram. Keep the other declarations.

Paste the string as it is. It holds non-breaking spaces and, with `word-break: keep-all`, lets WebKit measure the whole line. It holds line breaks, which give the element the height of the diagram, and some strings hold zero-width spaces (U+200B), which the browser needs to shape them completely. Escape `&` and `<` when you write it into HTML by hand.

Without the playground, one command writes a page with the diagram and its font inside:

```sh
node src/cli.js render examples/sign-in.mmd --html -o sign-in.html
```

## Diagram types

| First line | Font file in `build/` | CSS class | WOFF2 size |
|---|---|---|---|
| `erDiagram` | `erDiagram.woff2` | `diagram-er` | 444 KB |
| `erDiagram` with `direction LR` | `erDiagram-lr.woff2` | `diagram-er-lr` | 410 KB |
| `flowchart TD` (or `TB`, or no direction) | `flowchart.woff2` | `diagram-flow` | 426 KB |
| `flowchart BT` | `flowchart-bt.woff2` | `diagram-flow-bt` | 425 KB |
| `flowchart LR` | `flowchart-lr.woff2` | `diagram-flow-lr` | 525 KB |
| `flowchart RL` | `flowchart-rl.woff2` | `diagram-flow-rl` | 523 KB |
| `classDiagram` | `classDiagram.woff2` | `diagram-class` | 439 KB |
| `sequenceDiagram` | `sequenceDiagram.woff2` | `diagram-sequence` | 105 KB |
| `stateDiagram-v2` (or `stateDiagram`) | `stateDiagram.woff2` | `diagram-state` | 380 KB |
| `stateDiagram-v2` with `direction BT` | `stateDiagram-bt.woff2` | `diagram-state-bt` | 378 KB |
| `stateDiagram-v2` with `direction LR` | `stateDiagram-lr.woff2` | `diagram-state-lr` | 452 KB |
| `stateDiagram-v2` with `direction RL` | `stateDiagram-rl.woff2` | `diagram-state-rl` | 452 KB |

`graph` works in place of `flowchart`. Each diagram needs only its own font. `dsl.js` is 22 KB gzipped, and is needed only to compile, not to display.

## Syntax

This is a subset of Mermaid. The compiler rejects what it does not support, with the line number. It does not silently skip statements, with one exception: style properties that the fonts cannot draw are ignored (all `classDef` styles in an entity relationship diagram, and all but `fill` and `stroke` colours in a flowchart). In all diagram types, a line that starts with `%%` is a comment.

The `examples/` directory has more sources of each type.

### Entity relationship diagrams

```text
erDiagram
  customers["Shop customers"]:::blue {
    uuid id PK
    text email UK "unique"
  }
  orders {
    uuid id PK
    uuid customer_id FK
    uuid parent_id FK
  }
  customers ||--o{ orders : places
  orders |o..o{ orders : parent_id
```

- Entities: `name`, `name["Label"]`, and an optional attribute block of `type name [PK, FK, UK] ["comment"]`.
- Relationships: `||`, `|o`, `}o`, `}|` on the left, `||`, `o|`, `o{`, `|{` on the right, joined by `--` (solid) or `..` (dashed), then `: label`. The label can be `""`.
- Self relationships and cycles are drawn.
- A line joins an `FK` field when the label is the field name, or the field is named after the other entity (`customer_id` for `customers`). Otherwise it joins the two tables.
- `direction TB` (default) or `direction LR`.
- An entity takes a [colour](#colours). Without one, entities take the colours of the Mermaid theme in order.

| Limit | Maximum |
|---|---|
| Entities | 16 |
| Rows in an entity (attributes, plus relationships that join no field) | 12 |
| Relationships between two different entities | 32 |
| Relationships that reference one entity | 20 |
| Entity name, attribute name, comment | 32 characters |
| Attribute type | 24 characters |
| Relationship label | 15 characters; 10, 6 or 2 when its table has 7, 8 to 11, or more foreign keys |

Text can use printable ASCII except `"`, and Vietnamese letters. HTML tags and entities are rejected.

### Flowcharts

```text
flowchart LR
  start([Start]) --> paid{Paid?}
  paid -->|yes| ship[Ship order]:::success & mail[[Send receipt]]:::success
  paid -.->|no| retry(Retry payment) ==> start
```

- Shapes: `[rectangle]`, `(rounded)`, `([stadium])`, `[[subroutine]]`, `[(cylinder)]`, `((circle))`, `(((double circle)))`, `{diamond}`, `{{hexagon}}`, `>asymmetric]`, `[/lean right/]`, `[\lean left\]`, `[/trapezoid\]`, `[\inverted trapezoid/]`.
- Links: solid `--`, dotted `-.-` and thick `==`, ending in nothing, an arrow `>`, a circle `o` or a cross `x`, also at both ends (`<-->`, `o--o`, `x--x`). Longer forms such as `---->` are accepted. Text goes in `-->|label|` or `-- label -->`.
- `&` joins several nodes at once, edges can be chained, and `;` separates statements.
- Cycles and edges from a node to itself are drawn.
- Colours: each node takes an optional [colour](#colours).
- A quoted label (`id["text [1]"]`) may hold brackets and pipes. `<br/>` breaks a node label into two lines, and a long label wraps by itself.
- Not supported: Markdown in labels, `subgraph`, `linkStyle`, `click`, `direction`, invisible links (`~~~`), edge IDs and the `@{ shape: ... }` syntax.

| Limit | Maximum |
|---|---|
| Nodes | 24 |
| Edges | 36 |
| Edges into one node | 8 |
| Node label | 2 lines of 18 characters |
| Edge label | 8 characters; 4 when more than 4 edges enter its target |

Text can use printable ASCII and Vietnamese letters.

### State diagrams

```text
stateDiagram-v2
  [*] --> Cart
  Cart --> Cart : add
  Cart --> Paying : checkout
  Paying --> Cart : declined
  Paying --> [*] : ok
  state "Waiting for bank" as Paying
  class Paying warning
```

- States: `id`, `id : description`, `state "description" as id`. A second description is a second line, and a long one wraps by itself.
- Transitions: `a --> b`, with an optional `: label`. `[*]` is the start on the left of the arrow and the end on the right.
- Cycles and transitions from a state to itself are drawn.
- `state x <<choice>>`, `<<fork>>` and `<<join>>`.
- `direction TB` (default), `BT`, `LR` or `RL`.
- Colours: each state takes an optional [colour](#colours).
- Not supported: composite states (`state x { ... }`) and concurrency (`--`), notes, `click`, `hide` and `scale`.

The limits are those of [flowcharts](#flowcharts): 24 states (the start and the end count), 36 transitions, 8 into one state, and labels of 8 characters.

### Class diagrams

```text
classDiagram
  class Shape {
    <<abstract>>
    #String name
    +area() float
  }
  class Circle
  Shape <|-- Circle
  Canvas "1" o-- "*" Shape : holds
```

- Classes: `class Name`, `class Name["Label"]`, a `{ ... }` block or `Name : member`, and `<<annotation>>` in the block or before the name.
- A member with `(` is a method and goes into the lower compartment; its return type is shown after a colon. Visibility marks are shown as written, and `~Type~` as `<Type>`.
- Relations: a marker `<|`, `*`, `o` or `<` (or `|>`, `*`, `o`, `>`) at either end of a solid `--` or dashed `..` line, with an optional multiplicity in quotes at each end and a `: label`.
- The class written left of a relation stands above the other. Cycles and relations of a class with itself are drawn.
- Colours: each class takes an optional [colour](#colours).
- Not supported: `direction` other than `TB`, namespaces, notes, links and callbacks, the lollipop `()`, and the abstract `*` and static `$` classifiers.

| Limit | Maximum |
|---|---|
| Classes | 16 |
| Rows in a class (members, empty compartments, an annotation, relations to classes above) | 12 |
| Relations between two different classes | 32 |
| Relations that lead down from one class | 20 |
| Class name, member | 32 characters |
| Multiplicity | 4 characters; 1 where more than 6 relations meet a class |
| Relation label | 15 characters; 10, 6 or 2 when its class has 7, 8 to 11, or more relations to classes above |

Text can use printable ASCII except `"`, and Vietnamese letters.

### Colours

Entities, classes, flowchart nodes and states take a colour from a class of its name, with no `classDef` needed: `red` `orange` `amber` `yellow` `lime` `green` `emerald` `teal` `cyan` `sky` `blue` `indigo` `violet` `purple` `fuchsia` `pink` `rose` `gray` `slate`, and by meaning `success` (green), `warning` (amber), `danger` (red), `info` (sky), `muted` (gray) and `primary` (blue).

`classDef`, `class` and `style` work too: the fill (else the stroke) becomes the nearest of the 19 colours, and a `classDef` of a colour's name replaces it. White keeps the default theme. Mermaid itself shows a colour only for a class with a `classDef`, so add one if the source is also read there. Sequence diagrams take no classes.

### Sequence diagrams

```text
sequenceDiagram
  autonumber
  actor U as User
  participant A as Web app
  U->>A: Sign in
  loop every minute
    A-->>A: Refresh
  end
  Note over U,A: TLS only
```

- `participant` and `actor`, with an optional `as` name.
- Messages: `->`, `-->`, `->>`, `-->>`, `-x`, `--x`, including a message to itself. Each needs a text.
- `Note over`, `Note left of`, `Note right of`.
- `loop`, `alt` / `else`, `opt`, `par` / `and`, closed by `end`, nested at most 2 deep.
- `autonumber`, before the first message.
- Not supported: activation (`+`, `-`, `activate`), `-)`, `rect`, `box`, `create`, `destroy`, `critical`, `break`, `title`, `links`.

| Limit | Maximum |
|---|---|
| Participants | 8 |
| Rows (messages, notes and frame lines) | 40 |
| Participant name | 16 characters |
| Message | 20 characters |
| Note, frame condition | 18 characters |

Text can use printable ASCII except `;` and `#`, and Vietnamese letters.

## Browser support

Measured with the bundled examples, as text in a page:

| Engine | Result |
|---|---|
| Chromium 161 | Draws correctly. The tests also check that every line of the diagrams is painted. |
| Firefox 162 | Draws correctly. |
| WebKit 27.2 (Playwright), and the system WebKit of macOS 26.5.2 | Draws correctly. |

An earlier check on this project saw Safari's engine, on macOS and in the iOS simulator, lose the vertical positions in page text, which collapses a diagram. The macOS recheck above did not reproduce it, and iOS has not been rechecked. Test Safari and iOS before you rely on pasted text there. The playground draws on a canvas in Safari, which does not have the problem.

WebKit gives a text its width only when it measures each line in one piece, so keep `word-break: keep-all` from the copied CSS. Without it a wide diagram is cut off and the page does not scroll to it.

The text of a diagram is monospace (JetBrains Mono). The layout is simpler than Mermaid's and does not look the same. Left-to-right entity relationship diagrams keep their tables in source order within a column, so lines can cross where Mermaid would avoid it.

## Command line

`src/cli.js` needs Node 22.3 or later, no browser and no npm packages.

```sh
node src/cli.js check examples/ecommerce.mmd                    # silent, or the line that is wrong
node src/cli.js render examples/ecommerce.mmd                   # the string on stdout, the font name on stderr
node src/cli.js render examples/ecommerce.mmd -o shop.txt       # the string in a file
node src/cli.js render examples/ecommerce.mmd --html -o shop.html   # a page with the font inside
echo 'flowchart LR; a --> b' | tr ';' '\n' | node src/cli.js render -   # from stdin
```

`--html` reads the font from `build/`, so build first. A source error exits with status 1, wrong usage with status 2.

In JavaScript, `src/dsl.js` is an ES module without dependencies:

```js
import { compile, css } from "./src/dsl.js";

const { font, text } = compile("erDiagram\n  users ||--o{ posts : writes");
const style = css(font, "erDiagram.woff2");  // the @font-face and the class
```

`compile` throws an `Error` with a `line` property when the source is outside the subset.

## Build from source

```sh
uv run -m fontc.build                # all fonts, demo pages and the playground, in build/
uv run -m web.playground              # only the playground, after a change to the page or src/dsl.js
uv run playwright install chromium webkit    # once, for the tests
uv run pytest -q                      # after a build; also runs the Node tests
```

`build/` holds, for each font, a `.ttf`, a `.woff2` and a demo page with the font inside and no JavaScript (`erDiagram.html`, `flowchart.html`, `sequenceDiagram.html`, `stateDiagram.html` and the others). `index.html` is the playground, which runs `dsl.js` and its interface scripts.

## How it works

The compiler checks the source and writes one line of text that lists the boxes, their rows and their connections. It also orders the tables of a top-down entity relationship diagram and the nodes of a flowchart to reduce crossing lines.

The font does the rest with OpenType shaping. Lookups (GSUB and GPOS) read the string, assign each box a rank, count the rows and the lines, and then replace and move glyphs: box pieces, line segments, corners, markers and letters. Line breaks at the end of the string give the element the height of the drawing, which reaches below the first line of text. Colour comes from the font's `COLR` table; the CSS `color` sets the text colour.

The Python package `fontc/` (`build.py`, `*_build.py`, `erd_*.py`) generates those lookups from the limits above. The limits exist because a font has a fixed number of glyphs and lookups.

## Roadmap

Flowcharts, entity relationship, class, sequence and state diagrams work. [ROADMAP.md](ROADMAP.md) lists the other types that are planned.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Releases

1. On each push to `main`, [release-please](https://github.com/googleapis/release-please-action) keeps a release pull request with the next version and the changelog. The repository setting "Allow GitHub Actions to create and approve pull requests" must be on.
2. Merging it creates the tag `vX.Y.Z` and the GitHub Release. CI builds nothing.
3. The maintainer then runs `scripts/publish.sh` to see the plan and `scripts/publish.sh --yes` to carry it out. It builds and tests the tag, uploads the fonts, `dsl.js` and licences to the release, and pushes the tag `dist-vX.Y.Z` with `dist/` for jsDelivr.

A published font is at `https://cdn.jsdelivr.net/gh/8bu/diagram.tff@dist-vX.Y.Z/dist/flowchart.woff2`. After step 3, run `uv run -m web.playground`: **CSS** in the playground then points there, for as long as the compiler and the fonts are those of that release.

## Licences

The source code is under the MIT License, Copyright (c) 2026 8bu.dev ([LICENSE](LICENSE)). That licence does not cover the fonts or the third-party files below.

The built fonts, also those inside the demo pages, are modified versions of [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and are under the SIL Open Font License 1.1 only ([assets/OFL.txt](assets/OFL.txt)). Keep that file with the fonts when you share them. JetBrains Mono is a trademark of JetBrains s.r.o.; JetBrains does not endorse this project.

The playground's controls are Basecoat UI, with Tailwind CSS base styles and Lucide icons ([web/vendor/basecoat/LICENSE.md](web/vendor/basecoat/LICENSE.md)).

Made by [8bu.dev](https://8bu.dev).
