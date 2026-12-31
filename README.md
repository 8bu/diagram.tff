# <img src="assets/wordmark.png" alt="diagram.tff" width="320">

[![npm](https://img.shields.io/npm/v/diagram.tff?logo=npm)](https://www.npmjs.com/package/diagram.tff)
[![GitHub repository](https://img.shields.io/badge/GitHub-8bu%2Fdiagram.tff-181717?logo=github)](https://github.com/8bu/diagram.tff)
[![GitHub stars](https://img.shields.io/github/stars/8bu/diagram.tff)](https://github.com/8bu/diagram.tff/stargazers)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)
[![Fonts: OFL 1.1](https://img.shields.io/badge/fonts-OFL%201.1-blue)](assets/OFL.txt)
[![Mermaid-compatible](https://img.shields.io/badge/Mermaid-compatible-ff3670?logo=mermaid&logoColor=white)](https://mermaid.js.org)
[![By 8bu.dev](https://img.shields.io/badge/by-8bu.dev-18181b)](https://8bu.dev)

Mermaid-compatible diagrams, drawn by a font.

A small compiler, `src/dsl.js`, turns a subset of Mermaid into a string. A font built by this repository draws that string as an entity relationship diagram, a flowchart, a sequence diagram, a state diagram or a class diagram. The page that shows it needs no JavaScript, SVG or layout engine, except in [Safari and other WebKit browsers](#browser-support).

Both pictures below are text in a web page, drawn by these fonts:

<img src="assets/readme-erd.png" alt="Entity relationship diagram of an online shop, drawn by the erDiagram font" width="456">

<img src="assets/readme-sequence.png" alt="Sequence diagram of a sign-in, drawn by the sequenceDiagram font" width="620">

## Quick start

Open the [playground](https://8bu.dev/diagram.tff/). Then:

1. Write Mermaid in the editor.
2. Press **Copy text** to copy the string.
3. Press **Font** to download the two font files it needs, and **CSS** to copy the style.
4. Paste the string into an element with the class from that CSS.

The playground at 8bu.dev counts visits, copies, font downloads and example picks with PostHog, by diagram type. Your source and the compiled string are not sent.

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

### Safari and iOS need their own font

Each diagram type has two sets of one font. Load them as below; the copied CSS does.

| File | Colour table | For |
|---|---|---|
| `flowchart.woff2` | COLR v1 | every browser but Safari and the browsers on iOS |
| `flowchart-webkit.woff2` | COLR v0 | Safari, and every browser on iOS |

- **Safari and iOS need the `-webkit` file.** Newer iPhones draw the letters and markers of the default COLR v1 font as solid black boxes.
- **Never give the `-webkit` file to desktop Firefox.** It takes gigabytes of memory to draw a COLR v0 font and can crash.

The first rule gives every browser the default font. Only WebKit matches the second one, and there it wins:

```css
@font-face { font-family: "flowchart"; src: url("flowchart.woff2") format("woff2"); font-display: block; }
@supports (font: -apple-system-body) {
  @font-face { font-family: "flowchart"; src: url("flowchart-webkit.woff2") format("woff2"), url("flowchart.woff2") format("woff2"); font-display: block; }
}
```

Paste the string as it is. It holds non-breaking spaces and, with `word-break: keep-all`, lets WebKit measure the whole line. It holds line breaks, which give the element the height of the diagram, and some strings hold zero-width spaces (U+200B), which the browser needs to shape them completely. Escape `&` and `<` when you write it into HTML by hand.

Or use the command line (Node 22.3 or later), which writes a page with the diagram and its font inside (that page has no script, so it does not draw correctly in [Safari](#browser-support)):

```sh
npx diagram.tff render diagram.mmd --html -o diagram.html
```

## Diagram types

| First line | Font file | CSS class | WOFF2 size |
|---|---|---|---|
| `erDiagram` | `erDiagram.woff2` | `diagram-er` | 444 KB |
| `erDiagram` with `direction LR` | `erDiagram-lr.woff2` | `diagram-er-lr` | 410 KB |
| `flowchart TD` (or `TB`, or no direction) | `flowchart.woff2` | `diagram-flow` | 460 KB |
| `flowchart BT` | `flowchart-bt.woff2` | `diagram-flow-bt` | 463 KB |
| `flowchart LR` | `flowchart-lr.woff2` | `diagram-flow-lr` | 621 KB |
| `flowchart RL` | `flowchart-rl.woff2` | `diagram-flow-rl` | 611 KB |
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
| Node label | 2 lines of 22 characters |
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

The limits are those of [flowcharts](#flowcharts): 24 states (the start and the end count), 36 transitions, 8 into one state, transition labels of 8 characters, and state labels of 2 lines of 18 characters.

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

`classDef`, `class` and `style` work too: the fill (else the stroke) becomes the nearest of the 19 colours, and a `classDef` of a colour's name replaces it. A flowchart or state node without a class takes the colours of Mermaid's default theme, and stays white if you ask for white (`fill:#fff`); in an ERD or class diagram, white keeps the theme colour. Mermaid itself shows a colour only for a class with a `classDef`, so add one if the source is also read there. Sequence diagrams take no classes.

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

## Pan and zoom viewer

`src/viewer.js` puts a diagram into a bordered box of fixed height that pans and zooms. It is one ES module without dependencies, and works in every engine: it keeps the page text in Chromium and Firefox and draws on a canvas in WebKit. Copy the file next to your page (it is also `diagram.tff/viewer.js` in the npm package, and in `dist/` on the CDN from the next release), keep the font and CSS of the diagram, and add:

```html
<pre class="diagram-flow" aria-label="Checkout">the copied string</pre>
<script type="module">
import { viewer } from "./viewer.js";
for (const pre of document.querySelectorAll('pre[class^="diagram-"]')) viewer(pre);
</script>
```

- The diagram starts fitted to the width of the box, at most at the font size of the `<pre>`, which counts as 100 %.
- Drag or scroll to pan. Pinch, or turn the wheel with Ctrl or Cmd, to zoom. A plain wheel scrolls the box, and the page at its ends.
- The buttons zoom out, show the zoom (press for 100 %), zoom in and fit to width. With the focus in the box, the arrow keys scroll, `+` and `-` zoom and `0` fits.

Set the look with CSS variables on the box or an ancestor:

```css
.diagram-viewer { --viewer-height: 32rem; --viewer-border: #d5dae3; --viewer-radius: 8px; }
```

Also `--viewer-background`, `--viewer-color` and `--viewer-button` (the buttons' text and background) and `--viewer-focus`. The lines of a diagram have their own colours, so keep the background light.

A copy-code script on your page must skip the diagram `<pre>` elements (`pre[class^="diagram-"]`): a button or other markup that it adds inside one breaks the diagram.

`viewer(pre)` resolves to `{ element, refresh }`. Call `refresh()` after your page changes the diagram's CSS `color`, for example with a theme switch: the canvas does not follow by itself. To change the text, call `viewer` on a new `<pre>`.

## Browser support

Measured with the bundled examples, as text in a page:

| Engine | Result |
|---|---|
| Chromium 161 | Draws correctly. The tests also check that every line of the diagrams is painted. |
| Firefox 162 | Draws correctly. |
| Safari and other WebKit, including every browser on iOS | **Page text does not draw correctly.** Draw it on a canvas, as below. |

WebKit ignores the vertical positions that a font gives to glyphs (GPOS y offsets) when it paints page text, so the rows of a diagram collapse into one. It applies them to canvas text. No CSS changes this, and the fonts depend on those positions. It was seen in a WebKit 27.2 window on macOS 26.5.2, also with a test font of one positioning rule. Playwright's WebKit and offscreen snapshots of the system WebKit draw page text correctly, so they do not show the problem. Test in a real window.

The playground already draws on a canvas in Safari. On your own page, keep the font, the CSS and the `<pre>`, and use [the viewer](#pan-and-zoom-viewer), which also does this. For the canvas alone, without the box:

```html
<script type="module">
import { drawInWebKit } from "./viewer.js";
for (const pre of document.querySelectorAll('pre[class^="diagram-"]')) drawInWebKit(pre);
</script>
```

The canvas is as large as the drawing at the font size of the `<pre>`, and is transparent. Your page must size and scroll it (a wide diagram does not shrink or scroll by itself) and give it a background that suits its colours in each theme. Call the function again, on a new `<pre>`, if the font size changes.

WebKit gives a text its width only when it measures each line in one piece, so keep `word-break: keep-all` from the copied CSS. Without it a wide diagram is cut off and the page does not scroll to it.

The text of a diagram is monospace (JetBrains Mono). The layout is simpler than Mermaid's and does not look the same. Left-to-right entity relationship diagrams keep their tables in source order within a column, so lines can cross where Mermaid would avoid it.

## Command line

`npx diagram.tff` needs Node 22.3 or later, no browser and no other packages. The npm package holds the compiler and the WOFF2 fonts.

```sh
npx diagram.tff check shop.mmd                      # silent, or the line that is wrong
npx diagram.tff render shop.mmd                     # the string on stdout, the font name on stderr
npx diagram.tff render shop.mmd -o shop.txt         # the string in a file
npx diagram.tff render shop.mmd --html -o shop.html   # a page with the font inside
printf 'flowchart LR\n a --> b\n' | npx diagram.tff render -   # from stdin
```

A source error exits with status 1, wrong usage with status 2.

In JavaScript, after `npm install diagram.tff`, the compiler is an ES module without dependencies:

```js
import { compile, css } from "diagram.tff";

const { font, text } = compile("erDiagram\n  users ||--o{ posts : writes");
const style = css(font, "erDiagram.woff2");  // the @font-face rules (WebKit: erDiagram-webkit.woff2) and the class
```

`compile` throws an `Error` with a `line` property when the source is outside the subset.

## How it works

The compiler checks the source and writes one line of text that lists the boxes, their rows and their connections. It also orders the tables of a top-down entity relationship diagram and the nodes of a flowchart to reduce crossing lines.

The font does the rest with OpenType shaping. Lookups (GSUB and GPOS) read the string, assign each box a rank, count the rows and the lines, and then replace and move glyphs: box pieces, line segments, corners, markers and letters. Line breaks at the end of the string give the element the height of the drawing, which reaches below the first line of text. Colour comes from the font's `COLR` table; the CSS `color` sets the text colour.

The Python package `fontc/` (`build.py`, `*_build.py`, `erd_*.py`) generates those lookups from the limits above. The limits exist because a font has a fixed number of glyphs and lookups.

## Roadmap

Flowcharts, entity relationship, class, sequence and state diagrams work. [ROADMAP.md](ROADMAP.md) lists the other types that are planned.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) to build from source and send a change. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Releases

CI runs [release-please](https://github.com/googleapis/release-please) on every push to `main`. The build stays on the maintainer's machine, with `gh` logged in.

1. CI opens or updates the release pull request with the next version and the changelog.
2. Merge that pull request. CI creates the tag `vX.Y.Z` and the GitHub Release.
3. `scripts/publish.sh` builds and tests the tag, uploads the fonts, `dsl.js`, `viewer.js` and licences to the release, pushes the tag `dist-vX.Y.Z` with `dist/` for jsDelivr, and publishes the npm package (log in with `npm login` first). It only says what it would do; `--yes` does it.

`scripts/release.sh` is deprecated: it does steps 1 and 2 by hand, for when GitHub Actions does not run.

A published font is at `https://cdn.jsdelivr.net/gh/8bu/diagram.tff@dist-vX.Y.Z/dist/flowchart.woff2`. After step 3, run `uv run -m web.playground`: **CSS** in the playground then points there, for as long as the compiler and the fonts are those of that release.

## Licences

The source code is under the MIT License, Copyright (c) 2026 8bu.dev ([LICENSE](LICENSE)). That licence does not cover the fonts or the third-party files below.

The built fonts, also those inside the demo pages, are modified versions of [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and are under the SIL Open Font License 1.1 only ([assets/OFL.txt](assets/OFL.txt)). Keep that file with the fonts when you share them. JetBrains Mono is a trademark of JetBrains s.r.o.; JetBrains does not endorse this project.

The playground's controls are Basecoat UI, with Tailwind CSS base styles and Lucide icons ([web/vendor/basecoat/LICENSE.md](web/vendor/basecoat/LICENSE.md)). Its editor is set in [Geist Mono](https://github.com/vercel/geist-font), under the SIL Open Font License 1.1 ([web/vendor/geist-mono/GeistMono-OFL.txt](web/vendor/geist-mono/GeistMono-OFL.txt)).

Made by [8bu.dev](https://8bu.dev).
