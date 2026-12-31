// Compile a subset of Mermaid to a diagram font's string.
//
//   compile(source) -> {font, text}   the font family and the text it draws
//   css(font, url)                    the style that shows such a text
//
// Anything outside the subset throws an Error that names its `line`. The fonts do
// all the layout; this only translates and checks the input, orders the tables of
// a top-down ERD or class diagram and the nodes of a flowchart or state diagram,
// and finds the columns a sequence frame covers. The string formats are those of
// `schema.py`, `flow_schema.py` and `seq_schema.py`; a class diagram writes an
// ERD's with the marks of `notation.py`. The text is one such string, the padding
// it needs and the line breaks that give it height.

// Unicode white space and word characters, for use inside a class.
const WS = "\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const S = `[${WS}]`;
const W = "\\p{L}\\p{N}_";
const START = "[\\p{L}\\p{Nl}\\p{No}_]";  // a word character that is not a digit

const rx = (source, flags = "u") => new RegExp(source, flags);
const full = (source, flags) => rx(`^(?:${source})$`, flags);

export const LINE_BREAK = /\r\n|[\n\r]/;
// Mermaid ends no line at these and takes none as a space (VT and FF, inside an
// entity block, it does).
const STRAY = /[\v\f\x1c-\x1f\x85\u2028\u2029]/;
const TRIM = rx(`^${S}+|${S}+$`, "gu");
const strip = text => text.replace(TRIM, "");

const ERD = "erDiagram", ERD_LR = "erDiagram LR", SEQUENCE = "sequenceDiagram", CLASSES_FONT = "classDiagram";
// The font of a flowchart and of a state diagram, by its direction.
const directed = kind => ({ TD: kind, TB: kind, BT: `${kind} BT`, LR: `${kind} LR`, RL: `${kind} RL` });
const FLOWS = directed("flowchart"), STATES = directed("stateDiagram");
const CHARTS = [...Object.values(FLOWS), ...Object.values(STATES)];
// Text colour of each font, Mermaid's for an ERD: for whoever draws the string.
export const INK = {
  [ERD]: "#28253D", [ERD_LR]: "#28253D", [SEQUENCE]: "#333333", [CLASSES_FONT]: "#28253D",
  ...Object.fromEntries(CHARTS.map(font => [font, "#28253D"])),
};
// The file of each font, and the class its style takes: "flowchart LR" is
// flowchart-lr.woff2 and `diagram-flow-lr`.
export const FILES = {
  [ERD]: "erDiagram.woff2", [ERD_LR]: "erDiagram-lr.woff2", [SEQUENCE]: "sequenceDiagram.woff2",
  [CLASSES_FONT]: "classDiagram.woff2",
  ...Object.fromEntries(CHARTS.map(font => [font, `${font.replace(/ (\w+)$/, (_, d) => `-${d.toLowerCase()}`)}.woff2`])),
};
const CLASSNAMES = {
  [ERD]: "diagram-er", [ERD_LR]: "diagram-er-lr", [SEQUENCE]: "diagram-sequence", [CLASSES_FONT]: "diagram-class",
  ...Object.fromEntries(CHARTS.map(font => [font,
    "diagram-" + font.replace("flowchart", "flow").replace("stateDiagram", "state").replace(" ", "-").toLowerCase()])),
};

// The `@font-face` of a font and the class that shows its texts.
// `url` is the font for every browser but WebKit (Safari, every browser on iOS), which fills each glyph of its
// version 1 colour table solid and so loads `webkit`, a version 0 copy. No other browser may get the copy:
// Firefox takes gigabytes to draw it. Only WebKit knows the system font that the rule asks about.
export function css(font, url, webkit = url.replace(/\.woff2$/, "-webkit.woff2")) {
  const face = sources => `@font-face { font-family: "${font}"; src: ${sources
    .map(source => `url("${source}") format("woff2")`).join(", ")}; font-display: block; }`;
  // A copy that is missing beside `url` leaves WebKit with `url`.
  const forWebKit = webkit === url ? "" : `@supports (font: -apple-system-body) {
  ${face(webkit.startsWith("data:") ? [webkit] : [webkit, url])}
}
`;
  return `/* <pre class="${CLASSNAMES[font]}">the text</pre> */
${face([url])}
${forWebKit}.${CLASSNAMES[font]} { font: 64px/normal "${font}"; font-kerning: normal; letter-spacing: normal; text-transform: none;
  white-space: pre; word-break: keep-all; color: ${INK[font]}; }
`;
}

// A line of each font, design units: one em. A diagram hangs below the baseline,
// further than one line, so line breaks after its string give the text its height.
export const LINE_HEIGHT = 1000;
const ASCENT = {  // as the fonts are built
  [ERD]: 100, [ERD_LR]: 908, [SEQUENCE]: 100, [CLASSES_FONT]: 100,
  ...Object.fromEntries(CHARTS.map(font => [font, font.includes(" ") ? LINE_HEIGHT : 100])),
};
const BELOW = 100;  // ink below a diagram's last row: strokes

// Line breaks before a diagram that grows up from its baseline, `height` design
// units. The first line is not empty, so that HTML does not drop its line break.
function lead(font, height) {
  const lines = Math.ceil((height - ASCENT[font]) / LINE_HEIGHT);
  return lines > 0 ? "\u200b" + "\n".repeat(lines) : "";
}

// `depth` is how far the diagram reaches below the baseline, in design units.
function tail(font, depth) {
  const lines = Math.ceil((ASCENT[font] + depth + BELOW) / LINE_HEIGHT);
  // The last line is not empty, so that trimming white space leaves the height.
  return lines > 1 ? "\n".repeat(lines - 1) + "\u200b" : "";
}

// Chromium 161 (HarfBuzz of November 2026) stops shaping after 4,096 units of
// work for every character, and a top-down ERD needs more than its own length:
// zero-width characters after the string pay for the rest. The bound is fitted
// to the work counted in that HarfBuzz on random and at-limit schemas, with a
// margin of 15 %; newer HarfBuzz allows 16 times as much.
export function padding(string) {
  const n = string.length;
  const count = mark => string.split(mark).length - 1;
  const tables = count("["), keys = count(">"), rows = tables + count("|");
  const units = 305 + 0.14 * n + 15 * keys + n * (2.3 * keys + 3.15 * tables) / 100 + 0.0045 * n * rows +
    keys * tables * (2.5 + 0.014 * rows) + 0.023 * rows * tables;
  return "\u200b".repeat(Math.max(0, Math.ceil(units) - n));
}

// The same for a flowchart, whose work grows with its edges: the most counted in
// Chromium 161, on random and at-limit charts, was 2,811 characters for 36 edges.
// A chart without edges needs padding too, or Chromium draws none of it.
export function flowPadding(string) {
  const edges = string.split("|").length - 1;
  return "\u200b".repeat(400 + 80 * edges);
}

const FLOW_HEADER = full(`(?:flowchart|graph)(?:${S}+(TD|TB|BT|LR|RL))?`);
// The class, style and class-of statements of a flowchart and of an ERD.
const CLASS_NAME = `[${W}\\-]+`;
const CLASS_NAMES = `${CLASS_NAME}(?:${S}*,${S}*${CLASS_NAME})*`;
const CLASS_DEF = full(`classDef${S}+(${CLASS_NAMES})${S}+([^${WS}].*)`);
const STYLE_OF = full(`style${S}+(${CLASS_NAME})${S}+([^${WS}].*)`);
const CLASS_OF = full(`class${S}+(${CLASS_NAMES})${S}+(${CLASS_NAME})`);
// What Mermaid takes in an ERD's style, between commas.
const STYLE = /^(?:[\w\-*:# \t]|[^\x00-\x7f])+$/;
const DIRECTION = full(`direction${S}+([${W}]+)`);

const NAME = `${START}[${W}\\-]*`;
const TYPE_OR_NAME = `(?:\\*|${START})[${W}\\-\\[\\]().,*]*`;  // of an attribute
// Mermaid's lexer takes a keyword wherever a word starts with one.
const KEYWORD =
  /^(?:(?:one|many|to|end|class|classDef|style|subgraph|erDiagram)\b|u(?=[.\-|])|o(?=[|{])|accTitle\s*:|accDescr\s*[:{])/i;
const KEY_WORD = /^(?:PK|FK|UK)\b/i;  // the same, in a block
const ALIAS = full(`${START}[${W}.*\\-]*|\\p{Nd}+(?:\\.\\p{Nd}+)?`);  // one that needs no quotes
// The entities a browser reads without a `;`.
const BARE_ENTITIES = ("AElig AMP Aacute Acirc Agrave Aring Atilde Auml COPY Ccedil ETH Eacute Ecirc Egrave Euml GT " +
  "Iacute Icirc Igrave Iuml LT Ntilde Oacute Ocirc Ograve Oslash Otilde Ouml QUOT REG THORN Uacute Ucirc Ugrave " +
  "Uuml Yacute aacute acirc acute aelig agrave amp aring atilde auml brvbar ccedil cedil cent copy curren deg " +
  "divide eacute ecirc egrave eth euml frac12 frac14 frac34 gt iacute icirc iexcl igrave iquest iuml laquo lt " +
  "macr micro middot nbsp not ntilde oacute ocirc ograve ordf ordm oslash otilde ouml para plusmn pound quot " +
  "raquo reg sect shy sup1 sup2 sup3 szlig thorn times uacute ucirc ugrave uml uuml yacute yen yuml").split(" ");
// Mermaid would not show it as written: an entity, an HTML tag or comment, a directive.
const REWRITTEN = rx(`#[${W}]+;|&(?:${BARE_ENTITIES.join("|")}|[A-Za-z][A-Za-z0-9]+;|#[0-9]|#[Xx][0-9A-Fa-f])` +
  `|<[A-Za-z/!?]|%%\\{`);
const SWALLOWED = rx(`direction${S}+(?:TB|BT|RL|LR)`, "iu");
// `id`, `id[Label]` or `id["Label"]`, then a class and the opening of a block.
const ENTITY = full(`(${NAME})(?:${S}*\\[${S}*("[^"]*"|[^\\[\\]"]*?)${S}*\\])?(?::::([${W}]+))?(${S}*\\{)?`);
const KEY = "(?:[Pp][Kk]|[Ff][Kk]|[Uu][Kk])";
const ATTRIBUTE = full(
  `(${TYPE_OR_NAME})${S}+(${TYPE_OR_NAME})(?:${S}+(${KEY}(?:${S}*,${S}*${KEY})*))?(?:${S}*"([^"]*)")?`);
const RELATION = full(
  `(${NAME})(?::::([${W}]+))?${S}*(\\|o|\\|\\||\\}o|\\}\\|)(--|\\.\\.)(o\\||\\|\\||o\\{|\\|\\{)${S}*` +
  `(${NAME})(?::::([${W}]+))?${S}*:${S}*("[^"]*"|${NAME})`, "du");
// A marker's cardinality, in Mermaid's right-hand notation.
const CARD = { "||": "||", "|o": "o|", "o|": "o|", "}o": "o{", "o{": "o{", "}|": "|{", "|{": "|{" };
const MANY = ["o{", "|{"];

const LETTERS = "ABCDEFGHIJKLMNOP";
// An ERD text takes printable ASCII but `"`, and Vietnamese letters.
const vietnamese = new Set("đĐ");
for (const vowel of "aăâeêioôơuưy") {
  for (const tone of ["", "\u0300", "\u0301", "\u0309", "\u0303", "\u0323"]) {
    const letter = (vowel + tone).normalize();
    if (letter > "\x7f") vietnamese.add(letter).add(letter.toUpperCase());
  }
}

// The limits of schema.py and flow_schema.py (a test holds them together).
export const limits = {
  MAX_TABLES: 16, CLASSES: 19, THEMES: 12, MAX_FIELDS: 12, MAX_REFS: 32, MAX_INCOMING: 20,
  MAX_TABLE_NAME: 32, MAX_FIELD_NAME: 32, MAX_TYPE: 24, MAX_LABEL: 15, MAX_COMMENT: 32,
  MAX_NODES: 24, MAX_EDGES: 36, MAX_PORTS: 8, MAX_NODE_LABEL: 22, MAX_STATE_LABEL: 18, MAX_EDGE_LABEL: 8, CROWDED: 4, MAX_CROWDED_LABEL: 4,
  MAX_MULTIPLICITY: 4,
  MAX_PARTICIPANTS: 8, MAX_ROWS: 40, MAX_DEPTH: 2, MAX_NAME: 16, MAX_MESSAGE: 20, MAX_NOTE: 18, MAX_TITLE: 20,
  erdChar: rx(`^[ !#-~${[...vietnamese].join("")}]$`),
  classChar: rx(`^[ !#-~«»${[...vietnamese].join("")}]$`),
  flowChar: rx(`^[ -~${[...vietnamese].join("")}]$`),
  sequenceChar: rx(`^[ !"$-:<-~${[...vietnamese].join("")}]$`),
  // Longest label on a table with this many foreign keys: top to bottom, their
  // lines enter one edge side by side.
  labelLimit: keys => keys <= 6 ? 15 : keys === 7 ? 10 : keys <= 11 ? 6 : 2,
};
const { MAX_TABLES, CLASSES, THEMES, MAX_FIELDS, MAX_REFS, MAX_INCOMING, MAX_TABLE_NAME, MAX_FIELD_NAME,
  MAX_TYPE, MAX_LABEL, MAX_COMMENT, MAX_NODES, MAX_EDGES, MAX_PORTS, MAX_NODE_LABEL, MAX_STATE_LABEL,
  MAX_EDGE_LABEL, erdChar, flowChar, labelLimit , CROWDED, MAX_CROWDED_LABEL, classChar, MAX_MULTIPLICITY } = limits;
const { MAX_PARTICIPANTS, MAX_ROWS, MAX_DEPTH, MAX_NAME, MAX_MESSAGE, MAX_NOTE, MAX_TITLE, sequenceChar } = limits;

// A string in an error message, quoted and escaped.
function q(text) {
  const quote = text.includes("'") && !text.includes('"') ? '"' : "'";
  const escaped = text.replace(/[\\'"]|(?! )[\p{C}\p{Z}]/gu, c => {
    if (c === "\\" || c === quote) return "\\" + c;
    if (c === "'" || c === '"') return c;
    if ("\t\n\r".includes(c)) return JSON.stringify(c).slice(1, -1);
    const code = c.codePointAt(0);
    const [mark, width] = code < 0x100 ? ["x", 2] : code < 0x10000 ? ["u", 4] : ["U", 8];
    return "\\" + mark + code.toString(16).padStart(width, "0");
  });
  return quote + escaped + quote;
}

function fail(line, message) {
  throw Object.assign(new Error(`line ${line}: ${message}`), { line });
}

const length = text => [...text].length;

function checkText(line, what, value, limit, allowed) {
  if (!value || length(value) > limit) fail(line, `${what} ${q(value)} must have 1-${limit} characters`);
  const bad = [...new Set([...value].filter(c => !allowed.test(c)))];
  if (bad.length) {
    bad.sort((a, b) => a.codePointAt(0) - b.codePointAt(0));
    fail(line, `${what} ${q(value)} has unsupported characters ${q(bad.join(""))}`);
  }
}

// [line number, stripped text, text] of every line that is not a `%%` comment
// and holds something to read.
function sourceLines(source) {
  return source.normalize("NFC").split(LINE_BREAK)
    .map((raw, i) => [i + 1, strip(raw), raw])
    .filter(([, text, raw]) => (text || STRAY.test(raw)) && (!text.startsWith("%%") || text.startsWith("%%{")));
}

function checkStray(line, raw) {
  const found = STRAY.exec(raw);
  if (found) fail(line, `Mermaid takes ${q(found[0])} as neither a line break nor a space`);
}

// The ERD font, by the `direction` lines outside entity blocks.
function erdFont(lines) {
  let found, block = false;
  for (const [number, text] of lines) {
    const entity = ENTITY.exec(text);
    let match;
    if (block) block = text !== "}";
    else if (entity?.[4]) block = true;
    else if ((match = DIRECTION.exec(text))) {
      if (match[1] !== "TB" && match[1] !== "LR") {
        fail(number, `only 'direction TB' and 'direction LR' are supported, got ${q(text)}`);
      }
      if (found && found !== match[1]) fail(number, `two different directions: ${found} and ${match[1]}`);
      found = match[1];
    }
  }
  return found === "LR" ? ERD_LR : ERD;
}

const unquote = text => strip(strip(text).replace(/^"/, "").replace(/"$/, ""));

// Names with everything a name needs before it, else in source order.
// `needs` maps each name, in source order, to its [[needed name, line]]. When
// every waiting name waits on another, `stuck` picks the one to take.
function sortByNeed(needs, stuck) {
  const order = [], done = new Set(), waiting = [...needs.keys()];
  while (waiting.length) {
    let at = waiting.findIndex(name => needs.get(name).every(([need]) => done.has(need)));
    if (at < 0) at = stuck(waiting, done);
    order.push(...waiting.splice(at, 1));
    done.add(order.at(-1));
  }
  return order;
}

// Tables that need each other: take one of a group that needs nothing outside
// itself (Tarjan's first strongly connected component), the one with the fewest
// needs still waiting, so that few relationships run backwards.
const breakCycle = needs => (waiting, done) => {
  const unmet = name => needs.get(name).map(([need]) => need).filter(need => !done.has(need));
  const index = new Map(), stack = [];
  let group;
  const visit = name => {
    const at = index.size;
    let low = at;
    index.set(name, at);
    stack.push(name);
    for (const need of unmet(name)) {
      if (!index.has(need)) low = Math.min(low, visit(need));
      else if (stack.includes(need)) low = Math.min(low, index.get(need));
      if (group) return low;
    }
    if (low === at) group = stack.splice(stack.indexOf(name));
    return low;
  };
  visit(waiting[0]);
  const members = waiting.filter(name => group.includes(name));
  const fewest = Math.min(...members.map(name => unmet(name).length));
  return waiting.indexOf(members.find(name => unmet(name).length === fewest));
};

// ---- flowcharts -------------------------------------------------------------

// Node shapes, the longest openings first: [opening, closing, shape].
const BRACKETS = [
  ["(((", ")))", "double"], ["((", "))", "circle"], ["([", "])", "stadium"], ["[[", "]]", "subroutine"],
  ["[(", ")]", "cylinder"], ["[/", "/]", "lean_right"], ["[/", "\\]", "trapezoid"], ["[\\", "\\]", "lean_left"],
  ["[\\", "/]", "inv_trapezoid"], ["{{", "}}", "hexagon"], ["{", "}", "diamond"], ["[", "]", "rect"],
  ["(", ")", "round"], [">", "]", "asymmetric"],
];
const escapeRx = text => text.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&");
// Flowchart text is quoted, or holds no bracket, pipe or quote: the Mermaid rule.
const SHAPED = BRACKETS.map(([opening, closing, shape]) =>
  [shape, new RegExp(`${escapeRx(opening)}(${S}*"[^"]*"${S}*|[^\\[\\](){}|"]*?)${escapeRx(closing)}`, "uy")]);
const ID_AT = /\w+/y;
const CLASS_AT = /:::([\w-]+)/y;
const PIPE_TEXT = `(${S}*"[^"]*"${S}*|[^\\[\\](){}|"]*)`;
// A link in one piece, or with its text inside: `-- text -->`, `-. text .->`, `== text ==>`.
const LINK = rx(`${S}*([<xo]?)(-{2,}[-xo>]|={2,}[=xo>]|-?\\.+-[xo>]?)(?:${S}*\\|${PIPE_TEXT}\\|)?${S}*`, "uy");
const TEXT_LINKS = [["--", "-{2,}[-xo>]"], ["==", "={2,}[=xo>]"], ["-\\.", "\\.+-[xo>]?"]].map(([open, close]) =>
  rx(`${S}*([<xo]?)${open}${S}+${PIPE_TEXT.replace("*)", "*?)")}${S}+(${close})${S}*`, "uy"));
const AMP = rx(`${S}*&${S}*`, "uy");
const WORD = rx(`^[${W}]*`);
const MARKER_OF = { "<": "arrow", ">": "arrow", o: "circle", x: "cross" };
const RESERVED = new Set("end graph flowchart subgraph style linkStyle click class classDef direction call interpolate".split(" "));
// How a flowchart's string writes what else it would read as its own marks.
const FLOW_ESCAPES = { "[": "\u2200", "]": "\u2201", "|": "\u2202", "^": "\u2203" };
const FLOW_SHAPES = { rect: "", round: "r", stadium: "s", diamond: "d", circle: "o", double: "w", hexagon: "h",
  cylinder: "c", subroutine: "u", asymmetric: "a", lean_right: "p", lean_left: "q", trapezoid: "t",
  inv_trapezoid: "v", start: "b", end: "e", choice: "k", fork: "f" };
const FLOW_STYLES = { solid: "-", dotted: ".", thick: "=" };
const FLOW_MARKS = { arrow: ">", circle: "o", cross: "x", null: "-" };
const NODE_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWX";
const PORT_CODES = "0123456789abcdefghijklmnopqrstuvwxyz";

// The colours of the fonts, 1 on, with their Tailwind shades 100, 300, 500, 600
// and 800. A class of one of these names, or of a meaning below, takes it.
const SHADES = {
  red: "fee2e2 fca5a5 ef4444 dc2626 991b1b", orange: "ffedd5 fdba74 f97316 ea580c 9a3412",
  amber: "fef3c7 fcd34d f59e0b d97706 92400e", yellow: "fef9c3 fde047 eab308 ca8a04 854d0e",
  lime: "ecfccb bef264 84cc16 65a30d 3f6212", green: "dcfce7 86efac 22c55e 16a34a 166534",
  emerald: "d1fae5 6ee7b7 10b981 059669 065f46", teal: "ccfbf1 5eead4 14b8a6 0d9488 115e59",
  cyan: "cffafe 67e8f9 06b6d4 0891b2 155e75", sky: "e0f2fe 7dd3fc 0ea5e9 0284c7 075985",
  blue: "dbeafe 93c5fd 3b82f6 2563eb 1e40af", indigo: "e0e7ff a5b4fc 6366f1 4f46e5 3730a3",
  violet: "ede9fe c4b5fd 8b5cf6 7c3aed 5b21b6", purple: "f3e8ff d8b4fe a855f7 9333ea 6b21a8",
  fuchsia: "fae8ff f0abfc d946ef c026d3 86198f", pink: "fce7f3 f9a8d4 ec4899 db2777 9d174d",
  rose: "ffe4e6 fda4af f43f5e e11d48 9f1239", gray: "f3f4f6 d1d5db 6b7280 4b5563 1f2937",
  slate: "f1f5f9 cbd5e1 64748b 475569 1e293b",
};
const COLOURS = Object.keys(SHADES);
const MEANINGS = { success: "green", warning: "amber", danger: "red", info: "sky", muted: "gray", primary: "blue" };
const CLASS_COLOUR = new Map([...COLOURS.map((name, i) => [name, i + 1]),
  ...Object.entries(MEANINGS).map(([meaning, name]) => [meaning, COLOURS.indexOf(name) + 1])]);
// CSS names that are not names of colours above.
const CSS_NAMES = new Map([["grey", "#808080"], ["black", "#000000"], ["white", "#ffffff"], ["magenta", "#ff00ff"]]);
const rgbOf = hex => [0, 2, 4].map(at => parseInt(hex.slice(at, at + 2), 16));
const PALETTE_SHADES = COLOURS.flatMap((name, i) => SHADES[name].split(" ").map(hex => [i + 1, rgbOf(hex)]));

// The statements of a line: `;` ends one outside quotes, brackets and `|text|`.
function statements(text) {
  const found = [];
  let quoted = false, piped = false, depth = 0, from = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') quoted = !quoted;
    else if (quoted) continue;
    else if (c === "|") piped = !piped;
    else if ("([{".includes(c)) depth++;
    else if (")]}".includes(c)) depth = Math.max(0, depth - 1);
    else if (c === ";" && !piped && !depth) {
      found.push(text.slice(from, i));
      from = i + 1;
    }
  }
  return [...found, text.slice(from)].map(strip).filter(Boolean);
}

// The palette colour nearest to a CSS colour: 1-19, or 0 for white and none.
function paletteOf(value) {
  const css = strip(value).toLowerCase();
  if (COLOURS.includes(css)) return CLASS_COLOUR.get(css);
  let rgb;
  const hex = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/.exec(CSS_NAMES.get(css) ?? css);
  const call = /^rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)/.exec(css);
  if (hex) {
    const digits = hex[1].length < 6 ? [...hex[1]].map(d => d + d).join("") : hex[1];
    rgb = rgbOf(digits);
  } else if (call) {
    rgb = call.slice(1).map(v => Math.min(Number(v), 255));
  } else {
    return css === "none" || css === "transparent" ? 0 : null;
  }
  const [r, g, b] = rgb;
  // The "redmean" distance, which weighs the channels as the eye does.
  const apart = ([x, y, z]) => {
    const red = (r + x) / 2;
    return (2 + red / 256) * (r - x) ** 2 + 4 * (g - y) ** 2 + (2 + (255 - red) / 256) * (b - z) ** 2;
  };
  let best = 0, least = Infinity;
  for (const [color, shade] of PALETTE_SHADES) {
    const found = apart(shade);
    if (found < least) [best, least] = [color, found];
  }
  // A neutral near-white is white, unless it is a shade of the palette.
  return least && Math.min(...rgb) > 229 && Math.max(...rgb) - Math.min(...rgb) < 6 ? 0 : best;
}

// The colour of a style list, by its fill and then its stroke: 1-19, 0 for
// white, null when it names none.
function styleColor(line, style) {
  let white = null;
  for (const property of ["fill", "stroke"]) {
    const found = rx(`(?:^|,)${S}*${property}${S}*:${S}*(rgba?\\([^)]*\\)|[^,;]+)`, "u").exec(style);
    if (!found) continue;
    const color = paletteOf(found[1]);
    if (color === null) fail(line, `unknown colour ${q(strip(found[1]))}`);
    if (color) return color;
    white = 0;
  }
  return white;
}

const namesOf = written => written.split(",").map(strip);

// Take a `classDef`, `class` or `style` statement into `chart`; false for any
// other text. `check` refuses a style that Mermaid does not take.
function readColour(chart, line, text, check = () => {}) {
  let match;
  if ((match = CLASS_DEF.exec(text))) {
    check("classDef", match[2]);
    const color = styleColor(line, match[2]);
    for (const name of namesOf(match[1])) chart.classes.set(name, color);
  } else if ((match = STYLE_OF.exec(text))) {
    check("style", match[2]);
    chart.styles.push([match[1], styleColor(line, match[2])]);
  } else if ((match = CLASS_OF.exec(text))) {
    for (const name of namesOf(match[1])) {
      const node = chart.nodes?.get(name);  // of a chart; an ERD takes its classes last
      if (node) node.classes.push([line, match[2]]);
      else chart.classed.push([line, name, match[2]]);
    }
  } else return false;
  return true;
}

// The colour of each node or entity: its `style`, else its last class, else
// `classDef default`. A class without a colour of its own keeps that of its name.
function colorItems(items, { nodes, classes, styles, classed }) {
  // In a chart, a class given before its node gives way to the node's later ones.
  for (const [line, name, css] of nodes ? classed.toReversed() : classed) {
    items.get(name)?.classes[nodes ? "unshift" : "push"]([line, css]);
  }
  const colorOf = (line, name) => {
    if (!classes.has(name) && !CLASS_COLOUR.has(name)) {
      fail(line, `class ${q(name)} has no 'classDef' and is not a colour name`);
    }
    return classes.get(name) ?? CLASS_COLOUR.get(name) ?? null;
  };
  for (const item of items.values()) {
    item.color = classes.get("default") ?? null;
    for (const [line, name] of item.classes) item.color = colorOf(line, name) ?? item.color;
  }
  for (const [name, color] of styles) {
    const item = items.get(name);
    if (item && color !== null) item.color = color;
  }
}

// The drawn text of a label, its lines apart by `\n`.
function labelText(line, written) {
  const text = written.replace(/<br[ \t]*\/?>|\\n/gi, "\n");
  if (REWRITTEN.test(text)) fail(line, `Mermaid would not show ${q(text)} as written`);
  return text.split("\n").map(strip).filter(Boolean).join("\n");
}
function flowText(line, written) {
  if (/^\s*"`/.test(written)) fail(line, "Markdown in a label is not supported");
  return labelText(line, unquote(written));
}

// Record the node mentioned at `at` of a statement; returns [name, end] or null.
function mention(chart, line, text, at) {
  ID_AT.lastIndex = at;
  const id = ID_AT.exec(text);
  if (!id) return null;
  const name = id[0];
  if (RESERVED.has(name)) fail(line, `${q(name)} is a Mermaid keyword, not a node id`);
  let node = chart.nodes.get(name);
  if (!node) chart.nodes.set(name, node = { line, label: null, shape: "rect", classes: [] });
  let end = ID_AT.lastIndex;
  if (text.startsWith("@{", end)) fail(line, "the '@{ shape: ... }' syntax is not supported");
  for (const [shape, pattern] of SHAPED) {
    pattern.lastIndex = end;
    const match = pattern.exec(text);
    if (!match) continue;
    const label = flowText(line, match[1]);
    if (node.label !== null && (node.label !== label || node.shape !== shape)) {
      fail(line, `node ${q(name)} is already declared with another text or shape`);
    }
    Object.assign(node, { line, label, shape });
    end = pattern.lastIndex;
    break;
  }
  CLASS_AT.lastIndex = end;
  const css = CLASS_AT.exec(text);
  if (css) {
    node.classes.push([line, css[1]]);
    end = CLASS_AT.lastIndex;
  }
  return [name, end];
}

// The link at `at`: [{style, tail, head, label}, end] or null.
function link(line, text, at) {
  let tail, arrow, written, end;
  LINK.lastIndex = at;
  let match = LINK.exec(text);
  if (match) {
    [, tail, arrow, written] = match;
    end = LINK.lastIndex;
  } else {
    for (const pattern of TEXT_LINKS) {
      pattern.lastIndex = at;
      if ((match = pattern.exec(text))) {
        [, tail, written, arrow] = match;
        if (written.includes("--")) fail(line, `edge label ${q(written)} contains '--'`);
        end = pattern.lastIndex;
        break;
      }
    }
    if (!match) return null;
  }
  const head = MARKER_OF[arrow.at(-1)] ?? null;
  if (tail && MARKER_OF[tail] !== head) {
    fail(line, `a link that starts with ${q(tail)} must end with the same marker`);
  }
  const style = arrow.includes("=") ? "thick" : arrow.includes(".") ? "dotted" : "solid";
  const label = written === undefined ? null : flowText(line, written);
  return [{ style, head, tail: tail ? head : null, label }, end];
}

// The nodes of `a & b & c` at `at`: [names, end] or null.
function group(chart, line, text, at) {
  const names = [];
  for (;;) {
    const found = mention(chart, line, text, at);
    if (!found) return null;
    names.push(found[0]);
    AMP.lastIndex = found[1];
    if (!AMP.exec(text)) return [names, found[1]];
    at = AMP.lastIndex;
  }
}

// Nodes by name, in order of first mention, the edges in source order, and the colours.
function readFlow(lines) {
  const chart = { nodes: new Map(), edges: [], classes: new Map(), styles: [], classed: [], nouns: ["node", "edge"],
    maxLine: MAX_NODE_LABEL };
  for (const [number, whole, raw] of lines) {
    checkStray(number, raw);
    if (WORD.exec(whole)[0] === "classDef" && /;.*\S/.test(whole)) {
      fail(number, `text after ';' in a classDef: Mermaid takes one statement a line`);
    }
    for (const text of statements(whole)) {
      const word = WORD.exec(text)[0];
      // Mermaid draws a node that is only styled.
      const styled = word === "style" && STYLE_OF.exec(text);
      if (styled) mention(chart, number, styled[1], 0);
      if (readColour(chart, number, text)) continue;
      if (word === "subgraph" || word === "end") {
        fail(number, "'subgraph' is not supported: the font cannot draw nodes in groups");
      }
      if (RESERVED.has(word)) fail(number, `${q(word)} is not supported`);
      let found = group(chart, number, text, 0), complete = false;
      while (found) {
        const [sources, at] = found;
        if ((complete = at === text.length)) break;
        const joined = link(number, text, at);
        if (!joined) break;
        found = group(chart, number, text, joined[1]);
        for (const target of found?.[0] ?? []) {
          for (const source of sources) chart.edges.push({ line: number, source, target, ...joined[0] });
        }
      }
      if (!complete) {
        fail(number, "expected nodes such as 'id[text]' joined by links such as '-->', '-.->', '==>' or " +
          `'-->|label|', got ${q(text)}`);
      }
    }
  }
  return chart;
}

// Mark the edges that run back: those into a node of the path that leads to them.
function findCycles(nodes, edges) {
  const out = new Map([...nodes.keys()].map(name => [name, []]));
  for (const edge of edges) out.get(edge.source).push(edge);
  const state = new Map();  // 1: on the path, 2: done
  const visit = name => {
    state.set(name, 1);
    for (const edge of out.get(name)) {
      edge.back = state.get(edge.target) === 1 || edge.target === name;
      if (!edge.back && !state.has(edge.target)) visit(edge.target);
    }
    state.set(name, 2);
  };
  for (const name of nodes.keys()) {
    if (!state.has(name)) visit(name);
  }
}

// A label in one or two lines of at most `limit` characters.
function wrapLabel(line, what, label, limit) {
  let lines = label.split("\n");
  if (lines.length === 1 && length(label) > limit) {
    const words = label.split(" ");
    let best;
    for (let n = 1; n < words.length; n++) {
      const two = [words.slice(0, n).join(" "), words.slice(n).join(" ")];
      const long = Math.max(...two.map(length));
      if (long <= limit && (!best || long < Math.max(...best.map(length)))) best = two;
    }
    if (best) lines = best;
  }
  if (lines.length > 2) fail(line, `${what} ${q(label)} takes at most two lines`);
  for (const part of lines) checkText(line, what, part, limit, flowChar);
  return lines;
}

// [crossings, total horizontal length] with the nodes of rank r in the order rows[r].
function flowCost(edges, ranks, rows) {
  const widest = Math.max(...rows.map(row => row.length));
  const slot = new Map();
  for (const row of rows) row.forEach((name, column) => slot.set(name, widest - row.length + 2 * column));
  let crossings = 0, total = 0;
  edges.forEach((a, i) => {
    const x1 = slot.get(a.source), x2 = slot.get(a.target);
    // An edge that does not go to the next rank runs down the channels left of
    // all nodes, across whatever lies between: its ends weigh double.
    const near = ranks.get(a.target) - ranks.get(a.source) === 1;
    total += near ? Math.abs(x1 - x2) : 2 * (x1 + x2);
    for (const b of edges.slice(i + 1)) {
      if (ranks.get(a.source) !== ranks.get(b.source) || ranks.get(a.target) !== ranks.get(b.target)) continue;
      crossings += (x1 - slot.get(b.source)) * (x2 - slot.get(b.target)) < 0;
    }
  });
  return [crossings, total];
}

// The nodes rank by rank, in the order that makes the edges cross least, and each
// node's slot, in half node pitches from the left.
function placeNodes(order, incoming, edges) {
  const ranks = new Map();
  for (const name of order) ranks.set(name, Math.max(0, ...incoming.get(name).map(a => ranks.get(a.source) + 1)));
  let levels = Array.from({ length: Math.max(...ranks.values()) + 1 }, (_, r) => order.filter(n => ranks.get(n) === r));
  if (edges.length) levels = search(levels, rows => flowCost(edges, ranks, rows));
  const widest = Math.max(...levels.map(level => level.length));
  const slot = new Map();
  for (const level of levels) level.forEach((name, column) => slot.set(name, widest - level.length + 2 * column));
  return { order: levels.flat(), ranks, slot };
}

// The string of a flowchart or state diagram and how far it reaches.
function drawChart(chart, direction) {
  const { nodes, edges, nouns: [NODE, EDGE], maxLine } = chart;
  if (!nodes.size) fail(1, `no ${NODE}s`);
  colorItems(chart.nodes, chart);
  findCycles(nodes, edges);
  const forward = new Map([...nodes.keys()].map(name => [name, []]));
  for (const edge of edges) if (!edge.back) forward.get(edge.target).push(edge);
  const needs = new Map([...forward].map(([name, into]) => [name, into.map(a => [a.source, a.line])]));
  const sorted = sortByNeed(needs);
  // The limits are checked before the search for the best order.
  if (sorted.length > MAX_NODES) {
    fail(nodes.get(sorted[MAX_NODES]).line, `need 1-${MAX_NODES} ${NODE}s, got ${sorted.length}`);
  }
  const into = new Map([...nodes.keys()].map(name => [name, []]));
  edges.forEach((edge, n) => {
    if (n >= MAX_EDGES) fail(edge.line, `at most ${MAX_EDGES} ${EDGE}s, got ${edges.length}`);
    into.get(edge.target).push(edge);
    const { pseudo, label } = nodes.get(edge.target);
    if (into.get(edge.target).length > MAX_PORTS) {
      const name = pseudo ? edge.target : label ?? edge.target;
      fail(edge.line, `${NODE} ${q(name)} has more than ${MAX_PORTS} incoming ${EDGE}s`);
    }
  });
  for (const edge of edges) {
    if (edge.label === null) continue;
    const crowded = into.get(edge.target).length > CROWDED;
    if (edge.label.includes("\n")) fail(edge.line, `an ${EDGE} label takes one line`);
    checkText(edge.line, crowded ? `label of an ${EDGE} into a ${NODE} with over ${CROWDED} ${EDGE}s` : `${EDGE} label`,
      edge.label, crowded ? MAX_CROWDED_LABEL : MAX_EDGE_LABEL, flowChar);
  }
  const labels = new Map(sorted.map(name => {
    const node = nodes.get(name);
    if (node.pseudo) return [name, [" "]];  // its box holds no text
    const lines = wrapLabel(node.line, `${NODE} label`, node.label ?? name, maxLine);
    // Many ports need a wide node: its label is padded to take the widest.
    if (into.get(name).length > CROWDED && Math.max(...lines.map(length)) < 14) {
      const room = 14 - length(lines[0]);
      lines[0] = " ".repeat(room >> 1) + lines[0] + " ".repeat(room - (room >> 1));
    }
    return [name, lines];
  }));
  const { order, ranks, slot } = placeNodes(sorted, forward, edges);
  const escape = text => text.replace(/[[\]|^]/g, c => FLOW_ESCAPES[c]);
  const near = a => ranks.get(a.target) - ranks.get(a.source) === 1 ? 1 : 0;
  // Ports from left to right: the edges from the channels, then by source.
  const ports = new Map();
  for (const list of into.values()) {
    [...list].sort((a, b) => near(a) - near(b) || slot.get(a.source) - slot.get(b.source))
      .forEach((edge, j) => ports.set(edge, j));
  }
  const cell = (edge, other) => {
    const m = into.get(edge.target).length;
    return PORT_CODES[m * (m - 1) / 2 + ports.get(edge)] + FLOW_STYLES[edge.style] + FLOW_MARKS[edge.tail] +
      FLOW_MARKS[edge.head] + (edge.back ? "<" : "") + NODE_LETTERS[order.indexOf(other)] +
      (edge.label ? ":" + escape(edge.label) : "");
  };
  const string = order.map((name, i) => {
    const node = nodes.get(name);
    const cells = [
      ...edges.filter(e => !e.back && e.target === name).sort((a, b) => ports.get(a) - ports.get(b))
        .map(e => cell(e, e.source)),
      ...edges.filter(e => e.back && e.source === name).map(e => cell(e, e.target)),
    ];
    const label = labels.get(name).map(escape).join("^");
    const color = node.shape === "start" || node.shape === "end" ? null : node.color ?? null;  // the marks of `[*]` stay ink
    return `${color === null ? "" : NODE_COLOR_MARKS[color]}${NODE_LETTERS[i]}${FLOW_SHAPES[node.shape]}[${[label, ...cells].join("|")}]`;
  }).join("") + ";";
  // How far the chart reaches from its baseline: `flow_geometry.Frame.length` for
  // a chart that runs up or down, the lowest node for one that runs across.
  const down = direction !== "LR" && direction !== "RL";
  const channels = edges.filter(a => ranks.get(a.target) - ranks.get(a.source) !== 1).length;
  const top = edges.some(e => ranks.get(e.target) === 0) ? (down ? 4 : 8) : 0;
  const last = Math.max(...ranks.values());
  // The chart ends at its lowest node, in the last rank (`flow_geometry.Frame.centre`).
  const tall = order.some(name => ranks.get(name) === last && ["diamond", "circle", "double"].includes(nodes.get(name).shape));
  const reach = 280 + (tall ? 240 : 160) + 780 * last + 60 * (edges.length + channels + top);
  const pad = flowPadding(string);
  if (direction === "BT") return { string, pad, height: reach };
  if (!down) return { string, pad, height: 60 * channels + 40, depth: 240 + 300 * (Math.max(...slot.values()) + 1) };
  return { string, pad, depth: reach };
}

// ---- state diagrams ---------------------------------------------------------

const STATE_ID = `[${W}]+`;
const STATE_CLASS = `(?::::([${W}\\-]+))?`;
const ENDPOINT = `(\\[\\*\\]|${STATE_ID})${STATE_CLASS}`;
const TRANSITION = full(`${ENDPOINT}${S}*-->${S}*${ENDPOINT}(?:${S}*:(.*))?`);
const STATE_AS = full(`state${S}+"([^"]*)"${S}+as${S}+(${STATE_ID})${STATE_CLASS}`);
const STATE_DECL = full(`state${S}+(${STATE_ID})${STATE_CLASS}(?:${S}*(?:<<|\\[\\[)(fork|join|choice)(?:>>|\\]\\]))?`);
const STATE_LINE = full(`(${STATE_ID})${STATE_CLASS}(?:${S}*:(.*))?`);
const STATE_DIRECTION = full(`direction${S}+(TB|BT|LR|RL)`);
const STATE_PSEUDO = { fork: "fork", join: "fork", choice: "choice" };
const STATE_RESERVED = new Set(("state note direction class classDef style click linkStyle hide scale accTitle " +
  "accDescr stateDiagram").split(" "));

// The state of an id, declared by its first mention. `[*]` is the start where a
// transition leaves it and the end where one enters it: `ending`.
function stateOf(chart, line, id, css, ending = false) {
  const point = id === "[*]";
  if (STATE_RESERVED.has(id)) fail(line, `${q(id)} is a Mermaid keyword, not a state id`);
  if (point && css) fail(line, "'[*]' takes no class");
  const name = point && ending ? "[*] end" : id;
  let state = chart.nodes.get(name);
  if (!state) {
    const shape = point ? ending ? "end" : "start" : "round";
    chart.nodes.set(name, state = { line, label: null, shape, pseudo: point, classes: [] });
  }
  if (css) state.classes.push([line, css]);
  return [name, state];
}

// A description is a further line of its state's box.
function describe(line, id, state, written) {
  const text = labelText(line, written);
  if (!text) return;
  if (state.pseudo) fail(line, `${q(id)} is a fork, join or choice, which shows no text`);
  state.label = state.label === null ? text : `${state.label}\n${text}`;
  state.line = line;
}

function readState(lines) {
  const chart = { nodes: new Map(), edges: [], classes: new Map(), styles: [], classed: [],
    nouns: ["state", "transition"], maxLine: MAX_STATE_LABEL };
  let direction = "TB";
  for (const [number, text, raw] of lines) {
    checkStray(number, raw);
    const word = WORD.exec(text)[0];
    let match;
    if (text.endsWith("{") || text === "}" || text === "--") {
      fail(number, "composite states are not supported: the font cannot draw states inside states");
    }
    if (word === "note") fail(number, "notes are not supported");
    if (readColour(chart, number, text)) continue;
    if ((match = STATE_DIRECTION.exec(text))) {
      direction = match[1];
    } else if ((match = TRANSITION.exec(text))) {
      const [, from, fromClass, to, toClass, written] = match;
      const [source] = stateOf(chart, number, from, fromClass);
      const [target] = stateOf(chart, number, to, toClass, true);
      const label = written === undefined ? null : labelText(number, written) || null;
      chart.edges.push({ line: number, source, target, style: "solid", head: "arrow", tail: null, label });
    } else if ((match = STATE_AS.exec(text))) {
      const [, written, id, css] = match;
      describe(number, id, stateOf(chart, number, id, css)[1], written);
    } else if ((match = STATE_DECL.exec(text))) {
      const [, id, css, kind] = match;
      const [, state] = stateOf(chart, number, id, css);
      if (!kind) continue;
      const shape = STATE_PSEUDO[kind];
      if (state.label !== null || state.pseudo && state.shape !== shape) {
        fail(number, `state ${q(id)} is already declared as another kind`);
      }
      Object.assign(state, { shape, pseudo: true });
    } else if (!STATE_RESERVED.has(word) && (match = STATE_LINE.exec(text))) {
      const [, id, css, written] = match;
      const [, state] = stateOf(chart, number, id, css);
      if (written !== undefined) describe(number, id, state, written);
    } else if (STATE_RESERVED.has(word) && word !== "state") {
      fail(number, `${q(word)} is not supported`);
    } else {
      fail(number, "expected a transition such as 'a --> b : label', a state such as 'state \"text\" as a' or " +
        `'state a <<choice>>', got ${q(text)}`);
    }
  }
  // The start comes first: the transitions that run back are those towards it.
  const start = chart.nodes.get("[*]");
  if (start) chart.nodes = new Map([["[*]", start], ...chart.nodes]);
  return { chart, direction };
}

// ---- the ERD string ---------------------------------------------------------

// A table is {name, color, fields}; a color is 1-8 (a class), 9-20 (a theme
// colour) or null, the theme colour of the table's letter. A field is
// {name, type, pk, ref, card, parent, dashed, label, uk, fk, comment}, with
// `ref` = [table, row] (rows from 1; 0 is the table) or null.
function field(name, type, marks, link) {
  return { name, type, pk: false, uk: false, fk: false, comment: "", ...marks,
    ref: link?.ref ?? null, card: link?.card ?? "o{", parent: link?.parent ?? "||",
    dashed: link?.dashed ?? false, label: link?.label ?? "" };
}

const isLink = f => !f.name && !f.type && f.ref !== null;  // a relationship without a field
const isEmptyRow = f => !f.name && !f.type && f.ref === null;
// A relationship of table i with itself: a row of its own, with a loop beside it.
const isSelf = (f, i) => isLink(f) && f.ref[0] === i;
// The relationships of table i that run to other tables.
const keysOf = (table, i) => table.fields.filter(f => f.ref && f.ref[0] !== i);

// Check the limits; `line` is the line of the last addition to `tables`.
function validate(tables, line) {
  if (tables.length > MAX_TABLES) fail(line, `need 1-${MAX_TABLES} tables, got ${tables.length}`);
  let refs = 0;
  const incoming = tables.map(() => 0);
  for (const [i, table] of tables.entries()) {
    checkText(line, "table name", table.name, MAX_TABLE_NAME, erdChar);
    if (table.fields.length > MAX_FIELDS) {
      fail(line, `table ${q(table.name)} takes at most ${MAX_FIELDS} fields and unbound relationships`);
    }
    const keys = keysOf(table, i).length;
    for (const f of table.fields) {
      if (!isLink(f) && !isEmptyRow(f)) {
        checkText(line, "field name", f.name, MAX_FIELD_NAME, erdChar);
        checkText(line, "field type", f.type, MAX_TYPE, erdChar);
        if (f.comment) checkText(line, "comment", f.comment, MAX_COMMENT, erdChar);
      }
      if (!f.ref || isSelf(f, i)) continue;
      if (length(f.label) > labelLimit(keys)) {
        fail(line, `${table.name}.${f.name} label ${q(f.label)} must have at most ` +
          `${labelLimit(keys)} characters on a table with ${keys} relationships`);
      }
      refs++;
      const target = f.ref[0];
      if (++incoming[target] > MAX_INCOMING) {
        fail(line, `at most ${MAX_INCOMING} foreign keys may reference table ${q(tables[target].name)}`);
      }
    }
  }
  if (refs > MAX_REFS) fail(line, `at most ${MAX_REFS} foreign keys, got ${refs}`);
}

// The marks of the raw string, and how a text writes them there: U+2200 on.
const MARKS = "[]|*:>;?@#!&+~=%^";
const escape = text =>
  text.replace(/[[\]|*:>;?@#!&+~=%^]/g, c => String.fromCharCode(0x2200 + MARKS.indexOf(c)));
// A class colour is a capital, a theme colour a small letter (`schema.py`).
const COLOR_MARKS = "ABCDEFGHIJKLMNOPQRSabcdefghijkl";
// Of a flowchart node: 0 is white, then the class colours.
const NODE_COLOR_MARKS = `T${COLOR_MARKS}`;
const CARD_MARKS = { "o{": "", "||": "!", "o|": "&", "|{": "+" };  // at the key end
const PARENT_MARKS = { "||": "", "o|": "?", "o{": "@", "|{": "#" };  // at the referenced end

function encode(tables) {
  return tables.map((table, i) => {
    const cells = table.fields.map(f => {
      const ref = !f.ref ? "" : `>${LETTERS[f.ref[0]]}${f.ref[1]}${PARENT_MARKS[f.parent]}${CARD_MARKS[f.card]}` +
        `${f.dashed ? "~" : ""}${f.label ? "=" + escape(f.label) : ""}`;
      if (isLink(f)) return ref;
      if (isEmptyRow(f)) return "";
      const marks = `${f.pk ? "*" : ""}${f.uk ? "%" : ""}${f.fk ? "^" : ""}`;
      return `${marks}${escape(f.name)}:${escape(f.type)}${f.comment ? '"' + escape(f.comment) : ""}${ref}`;
    });
    const color = table.color ? COLOR_MARKS[table.color - 1] : "";
    return `${LETTERS[i]}${color}[${[escape(table.name), ...cells].join("|")}]`;
  }).join("") + ";";
}

// ---- the ERD compiler -------------------------------------------------------

function checkWord(line, word, rest) {
  if (KEYWORD.test(rest)) fail(line, `${q(word)} starts with a Mermaid keyword`);
}

// A quoted or bare text of the source, without its quotes.
function textOf(line, written) {
  const text = unquote(written);
  if (REWRITTEN.test(text)) fail(line, `Mermaid would not show ${q(text)} as written`);
  return text;
}

function addColumn(entity, entityName, line, text) {
  const part = ATTRIBUTE.exec(text);
  if (!part || KEY_WORD.test(part[1]) || KEY_WORD.test(part[2])) {
    fail(line, `expected 'type name [PK|FK|UK] ["comment"]', got ${q(text)}`);
  }
  const [, type, name, written = "", note = ""] = part;
  const keys = written.toUpperCase();
  const comment = textOf(line, note);
  if (entity.columns.some(column => column.name === name)) {
    fail(line, `field ${entityName}.${name} is already declared`);
  }
  entity.columns.push({ line, name, type, pk: keys.includes("PK"), fk: keys.includes("FK"),
    uk: keys.includes("UK"), comment, link: null });
}

// The entity of a name; a first mention declares it. `columns` stays null until
// its block, `links` holds its relationships without a field.
function entityOf(entities, name, line) {
  let entity = entities.get(name);
  if (!entity) {
    entities.set(name, entity = { line, classes: [], color: null, columns: null, title: null, links: [], selves: [] });
  }
  return entity;
}

function readRelation(entities, line, match) {
  const [text, left, leftClass, leftEnd, style, rightEnd, right, rightClass, written] = match;
  const quoted = written.startsWith('"');
  checkWord(line, left, text);
  checkWord(line, right, text.slice(match.indices[6][0]));
  if (!quoted) checkWord(line, written, text.slice(match.indices[8][0]));
  for (const [name, css] of [[left, leftClass], [right, rightClass]]) {
    const entity = entityOf(entities, name, line);
    if (css !== undefined) entity.classes.push([line, css]);
  }
  const label = textOf(line, written);
  if (label) checkText(line, "relationship label", label, MAX_LABEL, erdChar);
  return { line, left, right, leftCard: CARD[leftEnd], rightCard: CARD[rightEnd], dashed: style === "..", label };
}

function readEntity(entities, line, [, name, title, css, opening]) {
  const entity = entityOf(entities, name, line);
  if (css !== undefined) entity.classes.push([line, css]);
  if (title !== undefined) {
    if (title.startsWith('"')) {
      if (title === '""' || /[%\\]/.test(title)) {
        fail(line, `Mermaid takes no %, \\ or empty text in a quoted label, got ${title}`);
      }
    } else {
      if (!ALIAS.test(title)) fail(line, `a label of more than one word needs quotes, got ${q(title)}`);
      checkWord(line, title, title);
    }
    const drawn = textOf(line, title);
    if (entity.title !== null && entity.title !== drawn) fail(line, `two different labels for ${q(name)}`);
    Object.assign(entity, { line, title: drawn });
  }
  if (opening) {
    if (entity.columns) fail(line, `entity ${q(name)} is already declared`);
    Object.assign(entity, { line, columns: [] });
    return name;
  }
  return null;
}

function checkStyle(line, text, word, style) {
  // Before it reads the line, Mermaid drops the last `;` after a `#` colour and
  // takes `#name;` for one character.
  if (/(?:classDef|style).*:\S*#.*;/.test(text)) style = style.replace(/;(?=[^;]*$)/, "");
  const read = style.replace(/#\w+;/g, "x").replace(new RegExp(`;${S}*$`), "");
  if (!read.split(",").every(part => strip(part) && STYLE.test(part))) {
    fail(line, `Mermaid does not take the ${word} style ${q(style)}`);
  }
}

// Entities by name, in order of first mention and with their colours, and the relationships.
function readErd(lines) {
  const entities = new Map(), relations = [], chart = { classes: new Map(), styles: [], classed: [] };
  let block = null, match;
  for (const [number, text, raw] of lines) {
    // VT and FF are spaces inside a block: after its `{`, up to the `}` that ends it.
    const inside = block !== null ? /^[^}]*/ : text.endsWith("{") ? /\{.*/ : null;
    checkStray(number, inside ? raw.replace(inside, part => part.replace(/[\v\f]/g, " ")) : raw);
    if (block !== null) {
      if (text === "}") block = null;
      else if (text) addColumn(entities.get(block), block, number, text);
    } else if (readColour(chart, number, text, (word, style) => checkStyle(number, text, word, style))) {
      continue;
    } else if (DIRECTION.test(text)) {
      continue;  // `erdFont` reads the direction
    } else if (SWALLOWED.test(text)) {
      fail(number, "Mermaid reads a line that holds a 'direction' statement as that statement");
    } else if ((match = RELATION.exec(text))) {
      relations.push(readRelation(entities, number, match));
    } else if ((match = ENTITY.exec(text))) {
      checkWord(number, match[1], text);
      block = readEntity(entities, number, match);
    } else {
      fail(number, `expected 'name {' or 'parent ||--o{ child : label', got ${q(text)}`);
    }
  }
  if (block !== null) fail(entities.get(block).line, `entity ${q(block)} has no closing '}'`);
  if (!entities.size) fail(1, "no entities");
  colorItems(entities, chart);
  return [entities, relations];
}

// The field names that mean "a row of `parent`": customers -> customer_id.
function namedAfter(parent) {
  const name = parent.toLowerCase();
  const stems = [name, name.replace(/s$/, "")];
  if (name.endsWith("ies")) stems.push(name.slice(0, -3) + "y");
  if (/(s|x|ch|sh)es$/.test(name)) stems.push(name.slice(0, -2));
  return stems.map(stem => stem + "_id");
}

// Give every relationship to its child: to an FK field where one is known to
// refer to the parent, else to the child's table. One of an entity with itself
// is a loop on it, the left end above the right one.
// A field is taken by the relationship whose label names it, else by the one
// whose ends say so. A field that two claim alike goes to neither, so the order
// of the relationship lines does not matter.
function linkRelations(entities, relations) {
  const others = [];
  for (const relation of relations) {
    const { line, left, right, leftCard, rightCard, dashed, label } = relation;
    if (left === right) {
      entities.get(left).selves.push({ target: left, row: 0, card: rightCard, parent: leftCard, dashed, label, line });
      continue;
    }
    // The possible [parent, child, parent cardinality, child cardinality]. A
    // "many" end is the child; else both ways, left as the parent first.
    let ways = [[left, right, leftCard, rightCard], [right, left, rightCard, leftCard]];
    const leftMany = MANY.includes(leftCard), rightMany = MANY.includes(rightCard);
    if (leftMany !== rightMany) ways = ways.filter(way => !MANY.includes(way[2]));
    // No field holds the key of a many-to-many relationship.
    const keys = leftMany && rightMany ? [] : ways.flatMap(way =>
      (entities.get(way[1]).columns ?? []).filter(c => c.fk).map(column => [way, column]));
    others.push({ relation, ways, keys, named: keys.filter(([, column]) => column.name === label) });
  }
  const named = new Set(others.flatMap(other => other.named.map(([, column]) => column)));
  const claims = new Map();  // field -> how many relationships claim it
  for (const other of others) {
    const found = other.named.length ? other.named : other.keys.filter(([[parent], column]) =>
      !named.has(column) && namedAfter(parent).includes(column.name.toLowerCase()));
    other.match = found.length === 1 ? found[0] : null;
    if (other.match) claims.set(other.match[1], (claims.get(other.match[1]) ?? 0) + 1);
  }
  for (const { relation: { line, dashed, label }, ways, match } of others) {
    const [[parent, child, parentCard, card], column] =
      match && claims.get(match[1]) === 1 ? match : [ways[0], null];
    // A known key field attaches to the parent's key, when it has just one;
    // everything else runs from table to table.
    const keys = (entities.get(parent).columns ?? []).flatMap((c, i) => c.pk ? [i + 1] : []);
    const link = { target: parent, row: column && keys.length === 1 ? keys[0] : 0,
      card, parent: parentCard, dashed, label, line };
    if (column) column.link = link;
    else entities.get(child).links.push(link);
  }
}

// Left to right, a row sends all its lines from one point, so they need one
// marker there. Where relationships of different forms would leave one row, the
// later forms take the table's header, then empty rows added to the table.
export function separatePorts(source) {
  const forms = Object.keys(PARENT_MARKS);
  const tables = source.map(table => ({ ...table, fields: [...table.fields] }));
  tables.forEach((parent, p) => {
    const keys = tables.flatMap((table, c) =>
      table.fields.flatMap((f, n) => c !== p && f.ref?.[0] === p ? [[table, n, f]] : []));
    keys.sort((a, b) => forms.indexOf(a[2].parent) - forms.indexOf(b[2].parent));
    const ports = new Map();  // row of the parent -> the form that leaves it
    const free = (row, form) => (ports.has(row) || ports.set(row, form), ports.get(row) === form);
    let end = parent.fields.filter(f => !isLink(f)).length;  // where the next empty row goes
    for (const [table, n, f] of keys) {
      let row = f.ref[1];
      if (free(row, f.parent)) continue;
      row = [...ports].find(([, form]) => form === f.parent)?.[0] ?? 0;
      if (!free(row, f.parent)) {
        parent.fields.splice(end, 0, field("", ""));
        row = ++end;
        ports.set(row, f.parent);
      }
      table.fields[n] = { ...f, ref: [p, row] };
    }
  });
  return tables;
}

// ---- the order of a top-down ERD --------------------------------------------
// The font places the tables of one rank in their order in the string. The order
// with the fewest line crossings is found here, with the geometry of the font
// (`geometry.py`; a test holds the two together).
const UNIT = 100;
const SLOT = [10, 13], CENTRE = [8, 11];  // half a table pitch and half a table, in units, by width
const SPREAD = [[7, 10], [6, 10]];  // units a table edge spreads its ports over, either side
const GAP_PITCH = { 2: 10, 3: 8, 4: 6, 5: 4, 6: 4, 7: 3 };
const ROW = 170, TB_LANE = 40, MARKER = 200, BOTTOM = 440;
export const geometry = {
  ROW,
  SIDE: 1100,
  NUDGE: 30,
  portX(slot, i, n, end, wide) {
    let step = 0;
    if (n > 1) {
      const most = Math.floor(2 * SPREAD[end][wide] / (n - 1));
      step = Math.min(GAP_PITCH[n] ?? most, most);
    }
    return (slot * SLOT[wide] + CENTRE[wide] - Math.floor(step * (n - 1) / 2) + i * step) * UNIT;
  },
  band: lanes => Math.ceil((MARKER + BOTTOM + lanes * TB_LANE) / ROW),
  fromTop: lane => MARKER + lane * TB_LANE,
  fromBottom: lane => BOTTOM + lane * TB_LANE,
  sideChannel: k => 60 + k * 24,
  // 1 for a diagram of wide tables: what the font finds by itself.
  isWide(tables) {
    const fields = tables.flatMap(table => table.fields);
    const keys = tables.flatMap(keysOf);
    return Number(
      fields.some(f => length(f.name) > 11 || length(f.type) > 9 || length(f.comment) > 22) ||
      tables.some((table, i) => length(table.name) > 25 || keysOf(table, i).length > 4 ||
        keys.filter(f => f.ref[0] === i).length > 8));
  },
};

// Rank of each table: below all it references; else just above its nearest child.
function ranksOf(tables) {
  const ranks = [];
  for (const [i, table] of tables.entries()) {
    ranks.push(Math.max(0, ...keysOf(table, i).map(f => ranks[f.ref[0]] + 1)));
  }
  tables.forEach((table, i) => {
    const below = tables.flatMap((child, c) => keysOf(child, c).some(f => f.ref[0] === i) ? [ranks[c]] : []);
    if (below.length && !keysOf(table, i).length) ranks[i] = Math.min(...below) - 1;
  });
  return ranks;
}

// Rows of table i top to bottom: a relationship with another table takes none.
const rowsOf = (table, i) => table.fields.filter(f => !isLink(f) || isSelf(f, i)).length;

// Top to bottom, in row units: the gap above each rank, its top row, and the
// row below the last one.
function levelsOf(tables, keys, ranks, rows) {
  const bands = [], tops = [];
  let bottom = 0;
  rows.forEach((row, r) => {
    let lines = 0;
    for (const [child, , parent] of keys) {
      // Into this rank, or out of the one above to a later one.
      lines += (ranks[child] === r) + (ranks[parent] === r - 1 && ranks[child] > r);
    }
    bands.push(r ? geometry.band(lines) : 0);
    tops.push(bottom + bands[r]);
    bottom = tops[r] + Math.max(...row.map(i => rowsOf(tables[i], i))) + 1;
  });
  return { bands, tops, bottom };
}

// [crossings, total horizontal length] with the tables of rank r in the order rows[r].
function cost(tables, unordered, ranks, rows, wide) {
  const widest = Math.max(...rows.map(row => row.length));
  const slot = [], place = [];
  let n = 0;
  for (const row of rows) {
    row.forEach((i, column) => {
      slot[i] = widest - row.length + 2 * column;
      place[i] = n++;
    });
  }
  // Keys [child, row, parent] in the order of the string.
  const keys = [...unordered].sort((a, b) => place[a[0]] - place[b[0]] || a[1] - b[1]);
  const gap = keys.map(([child, , parent]) => ranks[child] - ranks[parent]);
  const skips = (k, rank) => gap[k] > 1 && ranks[keys[k][2]] === rank;
  const { bands, tops } = levelsOf(tables, keys, ranks, rows);
  const across = [], down = [];  // [key, at, from, to]
  keys.forEach(([child, , parent], k) => {
    const r = ranks[parent], d = ranks[child];
    let into = 0, intoAt = 0, out = 0, outAt = 0, lanes = 0, leaving = 0;
    keys.forEach(([c, , p], j) => {
      if (c === child) {
        if (j === k) intoAt = into;
        into++;
      }
      if (p === parent) {
        if (j === k) outAt = out;
        out++;
      }
      if (j < k) {
        lanes += ranks[c] === d;
        leaving += skips(j, r);
      }
    });
    const x1 = geometry.portX(slot[parent], outAt, out, 0, wide);
    let x2 = geometry.portX(slot[child], intoAt, into, 1, wide);
    if (gap[k] > 1 || x1 !== x2) x2 += geometry.NUDGE;
    const bottom = (tops[r] + rowsOf(tables[parent], parent) + 1) * ROW;
    const lane = (tops[d] - bands[d]) * ROW + geometry.fromTop(lanes);
    down.push([k, x2, lane, tops[d] * ROW]);
    if (gap[k] > 1) {
      const turn = tops[r + 1] * ROW - geometry.fromBottom(leaving);
      const side = geometry.sideChannel(k) - geometry.SIDE;
      down.push([k, x1, bottom, turn], [k, side, turn, lane]);
      across.push([k, turn, side, x1], [k, lane, side, x2]);
    } else {
      down.push([k, x1, bottom, lane]);
      across.push([k, lane, Math.min(x1, x2), Math.max(x1, x2)]);
    }
  });
  let crossings = 0, total = 0;
  for (const [j, at, left, right] of across) {
    total += right - left;
    for (const [k, x, top, end] of down) crossings += j !== k && left < x && x < right && top < at && at < end;
  }
  return [crossings, total];
}

const less = (a, b) => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);

function* permutations(items) {
  if (!items.length) yield [];
  for (let i = 0; i < items.length; i++) {
    for (const rest of permutations(items.filter((_, j) => j !== i))) yield [items[i], ...rest];
  }
}

function* orders(levels, at = 0) {
  if (at === levels.length) yield [];
  else {
    for (const row of permutations(levels[at])) {
      for (const rest of orders(levels, at + 1)) yield [row, ...rest];
    }
  }
}

// The rows with the lowest score: every order, or for many tables, the best
// found by swapping pairs.
function search(levels, score) {
  let count = 1;
  for (const level of levels) {
    for (let n = 2; n <= level.length; n++) count *= n;
  }
  if (count <= 5040) {
    let best, lowest;
    for (const rows of orders(levels)) {
      const found = score(rows);
      if (!best || less(found, lowest)) [best, lowest] = [rows, found];
    }
    return best;
  }
  const best = levels.map(level => [...level]);
  let lowest = score(best), improved = true;
  const swap = (row, a, b) => [row[a], row[b]] = [row[b], row[a]];
  while (improved) {
    improved = false;
    for (const row of best) {
      for (let a = 0; a < row.length; a++) {
        for (let b = a + 1; b < row.length; b++) {
          swap(row, a, b);
          const found = score(best);
          if (less(found, lowest)) [lowest, improved] = [found, true];
          else swap(row, a, b);
        }
      }
    }
  }
  return best;
}

// Relationships between two tables, as [child, row, parent].
const edgesOf = tables => tables.flatMap((table, i) =>
  table.fields.flatMap((f, row) => f.ref && f.ref[0] !== i ? [[i, row, f.ref[0]]] : []));

// The same diagram, its tables listed rank by rank in the best order found, and
// how deep it reaches. Each table keeps its colour.
function fewestCrossings(tables, wide = geometry.isWide(tables)) {
  const ranks = ranksOf(tables);
  const keys = edgesOf(tables);
  let levels = Array.from({ length: Math.max(...ranks) + 1 }, (_, r) => ranks.flatMap((rank, i) => rank === r ? [i] : []));
  if (keys.length) {
    levels = search(levels, rows => cost(tables, keys, ranks, rows, wide));
  }
  const order = levels.flat(), at = [];
  order.forEach((old, n) => at[old] = n);
  const ordered = order.map((old, n) => {
    const table = tables[old];
    const color = table.color ?? CLASSES + old % THEMES + 1;
    return {
      ...table,
      color: color === CLASSES + n % THEMES + 1 ? null : color,
      fields: table.fields.map(f => f.ref ? { ...f, ref: [at[f.ref[0]], f.ref[1]] } : f),
    };
  });
  return { tables: ordered, depth: levelsOf(tables, keys, ranks, levels).bottom * ROW };
}

// How deep a left-to-right diagram reaches: each column stacks its tables, an
// empty row and a header apiece, a free row between.
function columnDepth(tables) {
  const ranks = [], rows = [];
  for (const [i, table] of tables.entries()) {
    ranks.push(Math.max(0, ...keysOf(table, i).map(f => ranks[f.ref[0]] + 1)));
    rows[ranks[i]] = (rows[ranks[i]] ?? 0) + rowsOf(table, i) + 2;
  }
  return (Math.max(...rows.filter(Boolean)) - 1) * ROW;
}

function compileErd(lines, topDown) {
  const [entities, relations] = readErd(lines);
  linkRelations(entities, relations);
  const linksOf = entity => [...(entity.columns ?? []).flatMap(c => c.link ? [c.link] : []), ...entity.links];
  const needs = new Map([...entities].map(([name, e]) => [name, linksOf(e).map(l => [l.target, l.line])]));
  const order = sortByNeed(needs, breakCycle(needs));
  // A table can only refer to an earlier one: a relationship that runs back (in
  // a cycle) is drawn from the other end, each marker staying at its entity.
  const place = new Map(order.map((name, n) => [name, n]));
  const turn = (name, link) => entities.get(link.target).links.push(
    { ...link, target: name, row: 0, card: link.parent, parent: link.card });
  for (const [name, entity] of entities) {
    const back = link => place.get(link.target) > place.get(name);
    for (const column of entity.columns ?? []) {
      if (column.link && back(column.link)) {
        turn(name, column.link);
        column.link = null;
      }
    }
    for (const link of entity.links.filter(back)) turn(name, link);
    entity.links = entity.links.filter(link => !back(link));
  }
  // Without a class, an entity takes the theme colour of its place of first
  // mention, as in Mermaid.
  const themes = new Map([...entities.keys()].map((name, n) => [name, CLASSES + n % THEMES + 1]));
  const cell = (name, type, marks, link) =>
    field(name, type, marks, link && { ...link, ref: [order.indexOf(link.target), link.row] });

  // Validate after each addition, so that an error belongs to the line just added.
  const tables = [];
  order.forEach((id, n) => {
    const entity = entities.get(id);
    const name = entity.title ?? id;
    let color = entity.color || themes.get(id);  // white keeps the theme colour
    if (color === CLASSES + n % THEMES + 1) color = null;
    const table = { name, color, fields: [] };
    tables.push(table);
    validate(tables, entity.line);
    const cells = [
      ...(entity.columns ?? []).map(c => [c.line, cell(c.name, c.type,
        { pk: c.pk, uk: c.uk, fk: c.fk && !c.link, comment: c.comment }, c.link)]),
      ...[...entity.selves, ...entity.links].map(link => [link.line, cell("", "", {}, link)]),
    ];
    for (const [line, added] of cells) {
      table.fields.push(added);
      validate(tables, line);
    }
  });
  if (topDown) {
    const { tables: ordered, depth } = fewestCrossings(tables);
    const string = encode(ordered);
    return { string, pad: padding(string), depth };
  }
  const separated = separatePorts(tables);
  separated.forEach((_, n) => validate(separated.slice(0, n + 1), entities.get(order[n]).line));  // a row can fill a table
  return { string: encode(separated), depth: columnDepth(separated) };
}

// ---- class diagrams ---------------------------------------------------------

// A class diagram is drawn by the layout of a top-down ERD (`notation.py`): a
// class is a table of one column, its relations are relationships without a
// field, and the class written left of a relation stands above the other.

// A class name, with its type parameters.
const CLASS_ID = `${START}[${W}]*(?:~[${W}~, ]+~)?`;
const CLASS_DECL = full(`class${S}+(${CLASS_ID})(?:${S}*\\[${S}*"([^"]*)"${S}*\\])?(?::::([${W}\\-]+))?(?:${S}*(\\{)(${S}*\\})?)?`);
const ANNOTATION = `<<${S}*([${W} \\-]+?)${S}*>>`;
const ANNOTATION_OF = full(`${ANNOTATION}${S}*(${CLASS_ID})`);
const ANNOTATION_IN = full(ANNOTATION);
const MEMBER_OF = full(`(${CLASS_ID})${S}*:(?!::)(.*)`);
// `A "1" <|-- "*" B : label`: a marker at each end of a solid or dashed line.
const CLASS_LINK = rx(`^(${CLASS_ID})${S}*(?:"([^"]*)"${S}*)?(<\\||\\*|o(?=${S}*(?:--|\\.\\.))|<|\\(\\))?` +
  `(--|\\.\\.)(\\|>|\\*|o(?=[${WS}"])|>|\\(\\))?${S}*(?:"([^"]*)"${S}*)?(${CLASS_ID})(?:${S}*:(.*))?$`, "u");
const CSS_CLASS = full(`cssClass${S}+"([^"]*)"${S}+([${W}\\-]+)`);
const CLASS_END = { "<|": "triangle", "|>": "triangle", "*": "composition", o: "aggregation", "<": "arrow",
  ">": "arrow" };
const UNDRAWN = { note: "notes", namespace: "namespaces", click: "links", link: "links", callback: "links" };
// The marks of each end in the string (`notation.py`).
const UML_PARENTS = { none: "", triangle: "?", composition: "@", aggregation: "#", arrow: "%" };
const UML_CARDS = { none: "", triangle: "!", composition: "&", aggregation: "+", arrow: "^" };
const PARENT_MULTIPLICITY = "\u2220", CHILD_MULTIPLICITY = "\u2221", CENTRED = "\u2222";
// The longest name and member of a narrow class diagram, and the most relations
// up from and down from one class (`notation.py`).
const NARROW_NAMES = 25, NARROW_UP = 4, NARROW_DOWN = 8;
const CROWDED_END = 6;  // of relations at one end of a box: more leave room for one character

// `List~List~int~~` as Mermaid shows it: a `~` before a word opens, else it
// closes. A leading one is a member's package visibility.
function generics(line, text) {
  if ((text.replace(/^([+\-#]?)~/, "$1").match(/~/g)?.length ?? 0) % 2) fail(line, `unmatched '~' in ${q(text)}`);
  return text.replace(/(?<=[\p{L}\p{N}_])~(?=[\p{L}\p{N}_])/gu, "<").replace(/(?<!^[+\-#]?)~/g, ">");
}

function classOf(classes, line, written) {
  const id = written.replace(/~.*/, "");
  let found = classes.get(id);
  if (!found) {
    classes.set(id, found = { line, title: null, generic: id, annotation: null, attributes: [], methods: [],
      classes: [], color: null });
  }
  if (written !== id) found.generic = generics(line, written);
  return [id, found];
}

function annotate(line, found, name) {
  const annotation = `«${name}»`;
  if (found.annotation !== null && found.annotation !== annotation) fail(line, "a class takes one annotation");
  checkText(line, "annotation", annotation, MAX_TABLE_NAME, classChar);
  Object.assign(found, { line, annotation });
}

// A member as Mermaid shows it: a method's return type after a colon.
function addMember(line, found, written) {
  let text = strip(written);
  if (/[*$]$|\)[*$]/.test(text)) fail(line, "an abstract '*' or static '$' member is not supported");
  if (REWRITTEN.test(text.replace(/~/g, ""))) fail(line, `Mermaid would not show ${q(text)} as written`);
  const method = /^(.*\([^]*\))\s*:?\s*(.*)$/u.exec(text);
  if (method) text = method[2] ? `${method[1]} : ${method[2]}` : method[1];
  text = generics(line, text);
  checkText(line, "member", text, MAX_FIELD_NAME, classChar);
  found[method ? "methods" : "attributes"].push([line, text]);
}

function readClasses(lines) {
  const classes = new Map(), relations = [], chart = { classes: new Map(), styles: [], classed: [] };
  let block = null, match;
  for (const [number, text, raw] of lines) {
    checkStray(number, raw);
    if (block !== null) {
      if (text === "}") block = null;
      else if ((match = ANNOTATION_IN.exec(text))) annotate(number, classes.get(block), match[1]);
      else if (text) addMember(number, classes.get(block), text);
      continue;
    }
    const word = WORD.exec(text)[0];
    if (Object.hasOwn(UNDRAWN, word) && !CLASS_LINK.test(text) && !MEMBER_OF.test(text)) {
      fail(number, `${UNDRAWN[word]} are not supported`);
    }
    if ((match = CLASS_DECL.exec(text))) {
      const [, written, title, css, opening, closed] = match;
      const [id, found] = classOf(classes, number, written);
      if (css !== undefined) found.classes.push([number, css]);
      if (title !== undefined) found.title = generics(number, title);
      if (opening && !closed) block = id;
    } else if (word === "classDef" || word === "style") {
      if (!readColour(chart, number, text)) fail(number, `expected '${word} name fill:colour', got ${q(text)}`);
    } else if ((match = CSS_CLASS.exec(text))) {
      for (const name of namesOf(match[1])) chart.classed.push([number, name, match[2]]);
    } else if (word === "direction") {
      if (!/^direction\s+TB$/u.test(text)) fail(number, "a class diagram runs top to bottom ('direction TB') only");
    } else if ((match = ANNOTATION_OF.exec(text))) {
      annotate(number, classOf(classes, number, match[2])[1], match[1]);
    } else if ((match = CLASS_LINK.exec(text))) {
      const [, left, leftMany = "", leftEnd, line, rightEnd, rightMany = "", right, label = ""] = match;
      if (leftEnd === "()" || rightEnd === "()") fail(number, "the lollipop '()' interface is not supported");
      for (const many of [leftMany, rightMany]) {
        if (many) checkText(number, "multiplicity", many, MAX_MULTIPLICITY, classChar);
      }
      const shown = generics(number, textOf(number, label));
      if (shown) checkText(number, "relation label", shown, MAX_LABEL, classChar);
      const [parent] = classOf(classes, number, left), [child] = classOf(classes, number, right);
      relations.push({ line: number, parent, child, parentEnd: CLASS_END[leftEnd] ?? "none",
        childEnd: CLASS_END[rightEnd] ?? "none", parentMany: leftMany, childMany: rightMany, dashed: line === "..",
        label: shown });
    } else if ((match = MEMBER_OF.exec(text))) {
      addMember(number, classOf(classes, number, match[1])[1], match[2]);
    } else {
      fail(number, `expected 'class Name {', 'Name : member' or a relation such as 'A <|-- B', got ${q(text)}`);
    }
  }
  if (block !== null) fail(classes.get(block).line, `class ${q(block)} has no closing '}'`);
  if (!classes.size) fail(1, "no classes");
  colorItems(classes, chart);
  return [classes, relations];
}

// The rows of a class: the rest of its name, then its two compartments. A row
// that is `open` has no line below it.
function classRows(found, name) {
  const row = (line, text, marks) => ({ line, text, open: false, centre: false, ...marks });
  const rows = found.annotation === null ? [] : [row(found.line, name, { centre: true })];
  const { attributes, methods } = found;
  if (attributes.length || methods.length) {
    for (const members of [attributes, methods]) {
      const added = members.length ? members.map(([line, text]) => row(line, text, { open: true }))
        : [row(found.line, "", {})];
      added.at(-1).open = false;
      rows.push(...added);
    }
  }
  return rows;
}

function encodeClasses(tables) {
  return tables.map((table, i) => {
    const cells = table.fields.map(f => {
      if (!f.ref) return `${f.centre ? CENTRED : ""}${escape(f.name)}${f.open ? '"' : ""}`;
      return `>${LETTERS[f.ref[0]]}0${UML_PARENTS[f.parent]}${UML_CARDS[f.card]}${f.dashed ? "~" : ""}` +
        (f.parentMany && PARENT_MULTIPLICITY + escape(f.parentMany)) +
        (f.childMany && CHILD_MULTIPLICITY + escape(f.childMany)) + (f.label && "=" + escape(f.label));
    });
    const color = table.color ? COLOR_MARKS[table.color - 1] : "";
    return `${LETTERS[i]}${color}[${[escape(table.name) + (table.open ? '"' : ""), ...cells].join("|")}]`;
  }).join("") + ";";
}

function compileClasses(lines) {
  const [classes, relations] = readClasses(lines);
  const links = new Map([...classes.keys()].map(id => [id, []]));
  for (const relation of relations) links.get(relation.child).push(relation);
  const needs = new Map([...links].map(([id, list]) =>
    [id, list.filter(r => r.parent !== id).map(r => [r.parent, r.line])]));
  const order = sortByNeed(needs, breakCycle(needs));
  // A relation that runs back, in a cycle, is drawn from its other end, each
  // marker and multiplicity staying at its class.
  const place = new Map(order.map((id, n) => [id, n]));
  for (const id of order) {
    links.set(id, links.get(id).filter(r => {
      if (place.get(r.parent) <= place.get(id)) return true;
      links.get(r.parent).push({ ...r, parent: id, child: r.parent, parentEnd: r.childEnd, childEnd: r.parentEnd,
        parentMany: r.childMany, childMany: r.parentMany });
      return false;
    }));
  }
  const children = new Map(order.map(id => [id, 0]));
  for (const list of links.values()) {
    for (const r of list) if (r.parent !== r.child) children.set(r.parent, children.get(r.parent) + 1);
  }
  const tables = [];
  order.forEach((id, n) => {
    const found = classes.get(id);
    const name = found.title ?? found.generic;
    checkText(found.line, "class name", name, MAX_TABLE_NAME, classChar);
    if (tables.length >= MAX_TABLES) fail(found.line, `need 1-${MAX_TABLES} classes, got ${order.length}`);
    const table = { name: found.annotation ?? name, open: found.annotation !== null, fields: [],
      // Without a class, every box takes the theme's one colour.
      color: found.color || null };
    tables.push(table);
    const add = (line, cell) => {
      table.fields.push(cell);
      if (table.fields.length > MAX_FIELDS) {
        fail(line, `class ${q(name)} takes at most ${MAX_FIELDS} rows: members, empty compartments, ` +
          "an annotation and relations to classes above");
      }
    };
    for (const row of classRows(found, name)) {
      add(row.line, { name: row.text, type: "", ref: null, open: row.open, centre: row.centre });
    }
    // Relations of a class with itself come first.
    const own = links.get(id).filter(r => r.parent === id), others = links.get(id).filter(r => r.parent !== id);
    for (const r of [...own, ...others]) {
      if (r.parent === id && (r.parentMany || r.childMany)) {
        fail(r.line, "a relation of a class with itself takes no multiplicity");
      }
      for (const [many, crowd] of [[r.parentMany, children.get(r.parent)], [r.childMany, others.length]]) {
        if (length(many) > 1 && crowd > CROWDED_END) {
          fail(r.line, `multiplicity ${q(many)} takes one character where over ${CROWDED_END} relations meet a class`);
        }
      }
      add(r.line, { name: "", type: "", ref: [order.indexOf(r.parent), 0], card: r.childEnd, parent: r.parentEnd,
        dashed: r.dashed, label: r.label, parentMany: r.parentMany, childMany: r.childMany, line: r.line });
    }
  });
  const incoming = tables.map(() => 0);
  let refs = 0;
  tables.forEach((table, i) => {
    const keys = keysOf(table, i);
    for (const f of keys) {
      if (length(f.label) > labelLimit(keys.length)) {
        fail(f.line, `relation label ${q(f.label)} must have at most ${labelLimit(keys.length)} characters on a ` +
          `class with ${keys.length} relations to classes above`);
      }
      if (++refs > MAX_REFS) fail(f.line, `at most ${MAX_REFS} relations`);
      if (++incoming[f.ref[0]] > MAX_INCOMING) {
        fail(f.line, `at most ${MAX_INCOMING} relations may lead down from one class`);
      }
    }
  });
  // The font widens a diagram for a long text and for many lines on one box.
  const wide = Number(tables.some((table, i) => keysOf(table, i).length > NARROW_UP || incoming[i] > NARROW_DOWN ||
    [table.name, ...table.fields.map(f => f.name)].some(text => length(text) > NARROW_NAMES)));
  const { tables: ordered, depth } = fewestCrossings(tables, wide);
  const string = encodeClasses(ordered);
  return { string, pad: padding(string), depth };
}

// ---- sequence diagrams ------------------------------------------------------

const ID = `[${W}]+`;
const PARTICIPANT = full(`(participant|actor)${S}+(${ID})(?:${S}+as${S}+(.*))?`, "iu");
const NOTE = full(`note${S}+(over|left${S}+of|right${S}+of)${S}+(${ID})(?:${S}*,${S}*(${ID}))?${S}*:(.*)`, "iu");
const MESSAGE = full(`(${ID})${S}*(-->>|->>|-->|->|--x|-x|--\\)|-\\))${S}*([+\\-])?${S}*(${ID})${S}*:(.*)`);
const BLOCK = full(`(loop|alt|opt|par|else|and|end)(?:${S}+(.*))?`, "iu");
const UNSUPPORTED = new Set(("activate deactivate critical option break rect box create destroy link links " +
  "properties details title acctitle accdescr").split(" "));
// Mermaid reads these as statements, not as participant ids.
const KEYWORDS = new Set("participant actor note loop alt else opt par and end autonumber".split(" "));
const DIVIDERS = { else: "alt", and: "par" };

function compileSequence(lines) {
  const people = new Map(), rows = [], frames = [];
  let numbered = false, messages = 0;
  const person = (line, id) => {
    if (KEYWORDS.has(id.toLowerCase())) fail(line, `${q(id)} is a Mermaid keyword, not a participant id`);
    let found = people.get(id);
    if (!found) {
      if (people.size === MAX_PARTICIPANTS) fail(line, `at most ${MAX_PARTICIPANTS} participants`);
      people.set(id, found = { line, column: people.size, name: id, actor: false, declared: false });
    }
    return found;
  };
  // The columns a row reaches into: a frame around it covers them. -1 and one
  // past the last participant stand for what is beside an outer lifeline.
  const reach = (lo, hi) => {
    const frame = frames.at(-1);
    if (frame) [frame.lo, frame.hi] = [Math.min(frame.lo, lo), Math.max(frame.hi, hi)];
  };
  const addRow = (line, row) => {
    if (rows.length === MAX_ROWS) fail(line, `at most ${MAX_ROWS} rows (messages, notes and frame lines)`);
    rows.push(row);
  };
  const text = (line, what, value, limit) => {
    const found = strip(value);
    checkText(line, what, found, limit, sequenceChar);
    return found;
  };
  const condition = (line, value) => value ? `[${text(line, "frame condition", value, MAX_TITLE - 2)}]` : "";

  for (const [line, statement] of lines) {
    const word = WORD.exec(statement)[0].toLowerCase();
    let match;
    if ((match = MESSAGE.exec(statement))) {
      const [, from, arrow, activation, to, label] = match;
      if (activation) fail(line, "activation ('+', '-') is not supported");
      if (arrow.endsWith(")")) fail(line, `the arrow ${q(arrow)} is not supported`);
      const a = person(line, from).column, b = person(line, to).column;
      messages++;
      addRow(line, `${LETTERS[a]}${arrow}${LETTERS[b]}:${text(line, "message", label, MAX_MESSAGE)}`);
      reach(Math.min(a, b), a === b ? a + 1 : Math.max(a, b));
    } else if ((word === "participant" || word === "actor") && (match = PARTICIPANT.exec(statement))) {
      const [, kind, id, alias] = match;
      const found = person(line, id);
      if (found.declared) fail(line, `participant ${q(id)} is already declared`);
      Object.assign(found, { line, declared: true, actor: kind.toLowerCase() === "actor",
        name: alias === undefined ? id : strip(alias) });
    } else if (word === "note" && (match = NOTE.exec(statement))) {
      const [, side, first, second, label] = match;
      const place = side.split(rx(S))[0].toLowerCase();
      if (second !== undefined && place !== "over") fail(line, `a note ${place} of takes one participant`);
      const ends = [first, second ?? first].map(id => person(line, id).column);
      const [a, b] = [Math.min(...ends), Math.max(...ends)];
      const mark = { over: "^", left: "<", right: ">" }[place];
      const span = LETTERS[a] + (a === b ? "" : LETTERS[b]);
      addRow(line, `${mark}${span}:${text(line, "note", label, MAX_NOTE)}`);
      reach(place === "left" ? a - 1 : a, place === "right" ? b + 1 : b);
    } else if (word === "autonumber") {
      if (statement.toLowerCase() !== "autonumber") fail(line, "'autonumber' takes no arguments here");
      if (messages) fail(line, "'autonumber' must come before the first message");
      numbered = true;
    } else if ((match = BLOCK.exec(statement))) {
      const kind = match[1].toLowerCase(), depth = frames.length;
      if (kind === "end") {
        if (match[2] !== undefined) fail(line, `expected 'end', got ${q(statement)}`);
        if (!depth) fail(line, "no frame to 'end'");
        addRow(line, "}".repeat(depth));
        const { lo, hi } = frames.pop();
        reach(lo, hi);
      } else if (kind in DIVIDERS) {
        if (frames.at(-1)?.kind !== DIVIDERS[kind]) {
          fail(line, `'${kind}' belongs in ${kind === "else" ? "an alt" : "a par"} block`);
        }
        addRow(line, `${"|".repeat(depth)}:${condition(line, match[2])}`);
      } else {
        if (depth === MAX_DEPTH) fail(line, `frames nest at most ${MAX_DEPTH} deep`);
        frames.push({ line, kind, lo: Infinity, hi: -Infinity, row: rows.length });
        // Its span is known at the end.
        addRow(line, { frame: frames.at(-1), depth: depth + 1, title: condition(line, match[2]) });
      }
    } else if (UNSUPPORTED.has(word)) {
      fail(line, `${q(word)} is not supported`);
    } else {
      fail(line, "expected 'participant id', 'from->>to: text', 'Note over id: text', 'loop', 'alt', 'else', " +
        `'opt', 'par', 'and', 'end' or 'autonumber', got ${q(statement)}`);
    }
  }
  if (frames.length) fail(frames.at(-1).line, `'${frames.at(-1).kind}' is not closed by 'end'`);
  const count = people.size;
  if (!count) fail(1, "no participants");

  const statements = rows.map(row => {
    if (typeof row === "string") return row;
    const { frame: { kind, lo, hi }, depth, title } = row;
    const [first, last] = lo > hi ? [0, count - 1] : [lo, hi];
    const span = (first < 0 ? "<" : "") + LETTERS[Math.max(first, 0)] + LETTERS[Math.min(last, count - 1)] +
      (last === count ? ">" : "");
    return `${"{".repeat(depth)}${kind} ${span}:${title}`;
  });
  const names = [...people.values()].map(({ line, name, actor }) =>
    (actor ? "@" : "=") + text(line, "participant name", name, MAX_NAME));
  // The boxes above the first row and below the last.
  return { string: [...numbered ? ["#"] : [], ...statements, ...names, "."].join(";"),
    depth: 2 * 360 + rows.length * 300 };
}

export function compile(source) {
  const lines = sourceLines(source);
  const [number, header, raw] = lines.shift() ?? [1, "", ""];
  checkStray(number, raw);
  const drawn = (font, { string, pad = "", depth = 0, height = 0 }) =>
    // No U+0020: WebKit measures a text in pieces, split where it may break a
    // line, and the font shapes only the whole. `keep-all` in `css` does the rest.
    ({ font, text: lead(font, height) + string.replaceAll(" ", "\u00a0") + pad + (depth ? tail(font, depth) : "") });
  if (header === "erDiagram") {
    const font = erdFont(lines);
    return drawn(font, compileErd(lines, font === ERD));
  }
  if (header === "sequenceDiagram") return drawn(SEQUENCE, compileSequence(lines));
  if (header === "classDiagram" || header === "classDiagram-v2") return drawn(CLASSES_FONT, compileClasses(lines));
  if (header === "stateDiagram-v2" || header === "stateDiagram") {
    const { chart, direction } = readState(lines);
    return drawn(STATES[direction], drawChart(chart, direction));
  }
  const flow = FLOW_HEADER.exec(header);
  if (flow) return drawn(FLOWS[flow[1] ?? "TD"], drawChart(readFlow(lines), flow[1] ?? "TD"));
  if (header.startsWith("flowchart") || header.startsWith("graph")) {
    fail(number, `a flowchart runs TD, TB, BT, LR or RL, got ${q(header)}`);
  }
  fail(number, `expected 'erDiagram', 'flowchart', 'sequenceDiagram', 'stateDiagram-v2' or 'classDiagram', got ${q(header)}`);
}
