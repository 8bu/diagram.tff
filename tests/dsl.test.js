// node --test dsl.test.js
// golden.json is what the Python compiler that dsl.js replaced made of the same sources.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { randomSource } from "./dsl.cases.js";
import { compile } from "../src/dsl.js";

const root = join(import.meta.dirname, "..");
const read = name => readFileSync(join(root, name), "utf8");
const golden = JSON.parse(read("tests/golden.json"));

// The golden strings repeat neither the padding of a top-down string nor the
// line breaks that give a text its height.
const unpadded = text => text.split("\n").find(line => line.length > 1).replace(/\u200b+$/, "").replaceAll("\u00a0", " ");

// {font, text}, or {line, error} of a rejected source. Anything else is a crash.
function result(source) {
  try {
    const { font, text } = compile(source);
    const padded = font === "erDiagram" || /^(flowchart|stateDiagram)/.test(font);
    assert.equal(/[^\n\u200b]\u200b/.test(text), padded, "a top-down ERD, a flowchart and a state diagram are padded");
    return { font, text: unpadded(text) };
  } catch (error) {
    if (!error.line) throw error;
    return { line: error.line, error: error.message };
  }
}

test("golden cases", () => {
  for (const { source, ...expected } of golden.cases) assert.deepEqual(result(source), expected, source);
});

test("golden random schemas and charts", () => {
  for (let seed = 0; 8 * seed < golden.random.length; seed++) {
    const out = result(randomSource(seed));
    const written = "error" in out ? `${out.line}\n${out.error}` : `${out.font}\n${out.text}`;
    const hash = createHash("sha256").update(written).digest("hex").slice(0, 8);
    assert.equal(hash, golden.random.slice(8 * seed, 8 * seed + 8),
      `seed ${seed}:\n${randomSource(seed)}\ngot ${written}`);
  }
});

const erd = (...lines) => ["erDiagram", ...lines].join("\n") + "\n";
const rejects = (source, line, message) =>
  assert.throws(() => compile(source), error => error.line === line && message.test(error.message), source);

test("a label takes its field before any name does, in any order of lines", () => {
  const tables = ["employees {", "uuid id PK", "}", "shifts {", "uuid id PK", "uuid employee_id FK", "}"];
  const inferred = "employees ||--o{ shifts : staffs", named = "employees |o..o{ shifts : employee_id";
  for (const lines of [[inferred, named], [named, inferred]]) {
    const { text } = compile(erd(...tables, ...lines));
    assert.match(text, /employee_id:uuid>A1\?~=employee_id\|/, text);  // the dashed `|o` one is on the row
    assert.match(text, /\|>A0=staffs\]/, text);
  }
  // Two that claim one field alike: it is neither's.
  for (const [first, second] of [["staffs", "leads"], ["employee_id", "employee_id"]]) {
    const { text } = compile(erd(...tables, `employees ||--o{ shifts : ${first}`,
      `employees |o..o{ shifts : ${second}`));
    assert.match(text, /\^employee_id:uuid\|>A0/, text);
  }
});

test("markup that Mermaid would not show as written is refused", () => {
  for (const text of ["x &amp; y", "&lt;b&gt;", "&copy 2", "R&amp", "&#65", "<b>owns</b>", "a<b", "</i>",
    "a<!--c-->b", "#quot;", "a<br/>b"]) {
    rejects(erd(`a ||--o{ b : "${text}"`), 2, /as written/);
    rejects(erd(`a["${text}"]`), 2, /as written|quoted label/);
    rejects(erd("a {", `int id "${text}"`, "}"), 3, /as written/);
  }
  for (const text of ["R&D", "a & b", "&x", "a < b", "<1>", "x<>y", "a<-b", "x<=y", "a > b"]) {
    compile(erd(`a["${text}"]`, `a ||--o{ b : "${text}"`));
  }
});

test("only a newline ends a line", () => {
  for (const c of ["\v", "\f", "\x1c", "\x1f", "\x85", "\u2028", "\u2029"]) {
    rejects(erd(`aa${c}aa ||--o{ bb : owns`), 2, /neither a line break/);
    rejects(erd("aa ||--o{ bb : owns" + c), 2, /neither/);
    rejects(erd("aa", c, "bb"), 3, /neither/);
    rejects("flowchart LR\n" + `a-->b${c}c-->d`, 2, /neither/);
  }
  rejects("erDiagram\v\naa", 1, /neither/);
  rejects(erd("aa {", "}\v"), 3, /neither/);
  // Inside a block VT and FF are spaces, and a comment line may hold anything.
  compile(erd("%% a\vb", "aa {\v", "int\vid\f", "\v", "}"));
  assert.equal(compile("erDiagram\r\naa\rbb").text, compile(erd("aa", "bb")).text);
});

test("a classDef holds styles and nothing after them", () => {
  for (const style of ["fill:#fff;", "fill:#fff,stroke:#000", "stroke-dasharray: 5 5", "fill:#fff;stroke:#000"]) {
    compile(erd(`classDef c1 ${style}`, "aa"));
  }
  for (const style of ["fill:#fff; aa ||--o{ bb : owns", "fill:red;stroke:blue", "stroke-width:2.5px",
    "fill:rgb(1,2,3)", "a,", "a,,b"]) {
    rejects(erd(`classDef c1 ${style}`, "aa"), 2, /classDef style/);
  }
  rejects("flowchart LR\nclassDef c1 fill:#fff; a-->b\n", 2, /text after ';'/);
  compile("flowchart LR\nclassDef c1 fill:rgb(1,2,3);\na-->b\n");
});

test("the examples compile, to the strings the font tests use", () => {
  const examples = readdirSync(join(root, "examples")).filter(name => name.endsWith(".mmd"));
  for (const name of examples) compile(read(join("examples", name)));
  assert.equal(unpadded(compile(read("examples/ecommerce.mmd")).text), read("examples/ecommerce.erd").trim());
  assert.equal(unpadded(compile(read("examples/checkout.mmd")).text), read("examples/checkout.flow").trim());
});

const flow = (...lines) => unpadded(compile(["flowchart TD", ...lines].join("\n") + "\n").text);

test("flowchart shapes and links take Mermaid's forms", () => {
  const string = flow("a((t)) --- b(((t))) === c{{t}} -.- d[(t)]; e[[t]] --o f>t] --x g[/t/] <--> h[\\t\\]",
    "i[/t\\] o--o j[\\t/] x--x k([t])");
  assert.deepEqual([...string.matchAll(/[A-X]([a-z]?)\[t/g)].map(m => m[1]).sort(),
    ["a", "c", "h", "o", "p", "q", "s", "t", "u", "v", "w"]);
  // Written in one piece or around their text, of any length.
  for (const [written, code] of [["-->", "0-->"], ["--->", "0-->"], ["---", "0---"], ["==>", "0=->"],
    ["===", "0=--"], ["-.->", "0.->"], ["-..-", "0.--"], ["--o", "0--o"], ["--x", "0--x"], ["<-->", "0->>"],
    ["o--o", "0-oo"], ["x-.-x", "0.xx"], ["<==>", "0=>>"]]) {
    assert.equal(flow(`a ${written} b`), `A[a]B[b|${code}A];`, written);
    assert.equal(flow(`a ${written}|yes| b`), `A[a]B[b|${code}A:yes];`, written);
  }
  for (const written of ["-- yes -->", "-. yes .->", "== yes ==>", "-- yes ---"]) {
    assert.match(flow(`a ${written} b`), /^A\[a\]B\[b\|0..[->]A:yes\];$/, written);
  }
  assert.equal(flow("a & b --> c & d"), flow("a --> c", "b --> c", "a --> d", "b --> d"));
});

test("a link that runs back is written at its source", () => {
  assert.equal(flow("a --> b --> a"), "A[a]B[b|0-->A|0--><A];");
  assert.equal(flow("a --> a"), "A[a|0--><A];");
});

const COLOURS = ("red orange amber yellow lime green emerald teal cyan sky blue indigo violet purple fuchsia " +
  "pink rose gray slate").split(" ");

test("flowchart colours come from class names, classes and styles", () => {
  // Every name has a colour of its own, in the order of the fonts.
  assert.deepEqual(COLOURS.map(name => flow(`a:::${name}`)[0]), [..."ABCDEFGHIJKLMNOPQRS"]);
  for (const [meaning, name] of Object.entries({ success: "green", warning: "amber", danger: "red", info: "sky",
    muted: "gray", primary: "blue" })) {
    assert.equal(flow(`a:::${meaning}`), flow(`a:::${name}`), meaning);
  }
  assert.equal(flow("a:::warn --> b:::amber", "c", "classDef warn fill:#f96,stroke:#333", "class c warn"),
    flow("a:::orange --> b:::amber", "c:::orange"));
  assert.equal(flow("a", "style a fill:#22c55e"), flow("a:::green"));
  assert.equal(flow("a", "classDef default fill:#2563eb"), flow("a:::blue"));
  assert.equal(flow("a", "style a fill:#fff"), "T" + flow("a"));
  // A `classDef` says what its class looks like; without a colour, the name does.
  assert.equal(flow("a:::red", "classDef red fill:#dcfce7"), flow("a:::green"));
  assert.equal(flow("a:::red", "classDef red stroke-width:4px"), flow("a:::red"));
  assert.equal(flow("a:::red", "classDef red fill:#fff"), "T" + flow("a"));
});

test("a fill maps to the nearest palette colour", () => {
  const near = fill => flow("a", `style a fill:${fill}`);
  // The 100 shade that each colour is drawn with, and the CSS names.
  ("fee2e2 ffedd5 fef3c7 fef9c3 ecfccb dcfce7 d1fae5 ccfbf1 cffafe e0f2fe dbeafe e0e7ff ede9fe f3e8ff fae8ff " +
    "fce7f3 ffe4e6 f3f4f6 f1f5f9").split(" ").forEach((hex, i) => assert.equal(near(`#${hex}`), flow(`a:::${COLOURS[i]}`), hex));
  for (const [fill, name] of [["#f00", "red"], ["orange", "orange"], ["#f9f", "fuchsia"], ["rgb(34,197,94)", "green"],
    ["#000", "gray"], ["grey", "gray"]]) {
    assert.equal(near(fill), flow(`a:::${name}`), fill);
  }
  assert.equal(near("#fdfdfd"), "T" + flow("a"));
});

test("an ERD takes the colours of a flowchart", () => {
  const colour = (...lines) => unpadded(compile(erd("a", ...lines)).text);
  assert.equal(colour(), "A[a];");
  assert.equal(colour("a:::success"), "AF[a];");
  assert.equal(colour("style a fill:#dcfce7,stroke:#333"), "AF[a];");
  assert.equal(colour("classDef x,y fill:#dcfce7", "class a y"), "AF[a];");
  assert.equal(colour("a:::red", "classDef default fill:#dcfce7"), "AA[a];");
  assert.equal(colour("classDef default fill:#dcfce7"), "AF[a];");
  assert.equal(colour("style a fill:#fff"), "A[a];");  // white keeps the theme
  rejects(erd("a:::nope"), 2, /no 'classDef' and is not a colour name/);
  rejects(erd("a", "style a fill:url(x)"), 3, /style/);
});

test("a flowchart names what it cannot draw, with its line", () => {
  const at = (line, message, ...lines) => rejects(["flowchart TD", ...lines].join("\n") + "\n", line, message);
  at(2, /subgraph/, "subgraph one", "a", "end");
  at(2, /linkStyle/, "linkStyle 0 stroke:#f00");
  at(2, /same marker/, "a o--> b");
  at(2, /two lines/, "a[x<br>y<br>z]");
  at(2, /1-22 characters/, `a[${"x".repeat(23)}]`);
  rejects(`stateDiagram-v2\na : ${"x".repeat(19)}\n`, 2, /1-18 characters/);
  at(10, /more than 8 incoming/, ...Array.from({ length: 9 }, (_, i) => `n${i} --> z`));
  at(26, /need 1-24 nodes/, ...Array.from({ length: 25 }, (_, i) => `n${i}`));
  at(6, /over 4 edges/, "a-->z", "b-->z", "c-->z", "d-->z", "e-->|label| z");
  compile("flowchart TD\na[Một nhãn khá dài<br/>hai dòng] -->|đã trả| b\n");
});

test("flowchart statements keep Mermaid's meaning", () => {
  const chart = body => compile(`flowchart LR\nclassDef r fill:red\nclassDef b fill:blue\n${body}`).text;
  assert.equal(chart("a\nstyle b fill:red"), chart("a\nb\nstyle b fill:red"));
  assert.equal(chart("x\nclass x r\nx:::b"), chart("x:::b"));
  assert.equal(chart("class x r\nx:::b"), chart("x:::b"));
  for (const source of ["call --> b", "interpolate --> b", 'a["`**Bold**`"]']) {
    assert.throws(() => chart(source), { line: 4 }, source);
  }
});

const state = (...lines) => unpadded(compile(["stateDiagram-v2", ...lines].join("\n") + "\n").text);

test("a state diagram's states, start, end and pseudostates", () => {
  assert.equal(state("[*] --> a", "a --> [*] : done"), "Ab[ ]Br[a|0-->A]Ce[ |0-->B:done];");
  // The start comes first however late it is written: the transition back to it runs back.
  assert.equal(state("a --> b", "b --> a", "[*] --> a"), "Ab[ ]Br[a|2-->A]Cr[b|0-->B|1--><B];");
  assert.equal(state("state c <<choice>>", "state f [[fork]]", "state j <<join>>", "c --> f", "f --> j"),
    "Ak[ ]Bf[ |0-->A]Cf[ |0-->B];");
  assert.equal(state('state "Long name" as a', "a : second line", "b : Waiting", "a --> a : again"),
    "Ar[Long name^second line|0--><A:again]Br[Waiting];");
  assert.equal(state("a:::success --> b", "class b danger", "[*] --> a", "classDef default fill:#dcfce7"),
    "Ab[ ]FBr[a|0-->A]ACr[b|0-->B];");
});

test("a state diagram's direction picks its font", () => {
  for (const [written, font] of [[null, "stateDiagram"], ["TB", "stateDiagram"], ["BT", "stateDiagram BT"],
    ["LR", "stateDiagram LR"], ["RL", "stateDiagram RL"]]) {
    const source = ["stateDiagram", ...written ? [`direction ${written}`] : [], "[*] --> a"].join("\n");
    assert.equal(compile(source).font, font);
  }
});

test("a state diagram names what it cannot draw, with its line", () => {
  const at = (line, message, ...lines) => rejects(["stateDiagram-v2", ...lines].join("\n") + "\n", line, message);
  at(2, /composite states/, "state a {", "b --> c", "}");
  at(3, /composite states/, "a --> b", "--");
  at(3, /notes are not supported/, "a --> b", "note right of a : text");
  at(2, /'hide' is not supported/, "hide empty description");
  at(2, /takes no class/, "[*]:::success --> a");
  at(3, /another kind/, "state a <<fork>>", "state a <<choice>>");
  at(3, /shows no text/, "state a <<choice>>", "a : text");
  at(2, /1-8 characters/, "a --> b : much too long");
  at(2, /at most two lines/, "a : one<br/>two<br/>three");
  at(2, /keyword/, "a --> note");
  at(2, /expected a transition/, "a -> b");
  at(1, /no states/);
  at(10, /state 'a' has more than 8 incoming transitions/, ..."bcdefghij".split("").map(n => `${n} --> a`));
  at(26, /need 1-24 states/, ...Array.from({ length: 25 }, (_, i) => `s${i}`));
});

// The marks of the grammar that a text writes as U+2200 on, back as written.
const plain = text => text.replace(/[\u2200-\u2210]/g, c => "[]|*:>;?@#!&+~=%^"[c.charCodeAt(0) - 0x2200]);
const classes = (...lines) => unpadded(compile(["classDiagram", ...lines].join("\n") + "\n").text);

test("a class diagram's boxes, members and relations", () => {
  assert.equal(classes("class A"), "A[A];");
  // Two compartments, a method's type after a colon, generics in angle brackets.
  const block = classes("class A {", "int n", "run() List~List~int~~", "}");
  assert.equal(block, classes("A : int n", "A : run() List~List~int~~"));
  assert.equal(plain(block), "A[A|int n|run() : List<List<int>>];");
  assert.equal(classes("class A", "A : x"), classes("class A {", "x", "}"));
  assert.equal(compile("classDiagram-v2\nclass A\n").font, "classDiagram");
  // The left class stands above, whichever end has the marker.
  for (const source of ["A <|-- B", "A --|> B", "A o.. B", "A --> B"]) assert.match(classes(source), /^A\[A\]B\[B\|>A0/, source);
  // A cycle runs back from the other end, each marker staying at its class.
  assert.equal(classes('A <|-- B', 'B "2" *-- A'), classes('A <|-- B', 'A --* "2" B'));
});

test("a class diagram names what it cannot draw, with its line", () => {
  const at = (line, message, ...lines) => rejects(["classDiagram", ...lines].join("\n") + "\n", line, message);
  at(2, /namespaces are not supported/, "namespace x {", "class A", "}");
  at(2, /notes are not supported/, 'note "text"');
  at(2, /top to bottom/, "direction LR");
  at(2, /lollipop/, "A ()-- B");
  at(3, /classifier|abstract/, "class A {", "run()*", "}");
  at(2, /1-4 characters/, 'A "0..100" -- B');
  at(2, /takes no multiplicity/, 'A "1" -- A');
  at(2, /unmatched/, "A : List~int");
  at(2, /no closing/, "class A {");
  at(1, /no classes/);
  at(15, /at most 12 rows/, "class A {", ...Array.from({ length: 13 }, (_, i) => `f${i}`), "}");
  at(18, /need 1-16 classes/, ...Array.from({ length: 17 }, (_, i) => `class C${i}`));
  at(2, /expected/, "A -> B");
});
