// Random Mermaid sources, the same for the same seed. golden.json holds what the
// retired Python compiler made of them: a change here invalidates its hashes.

function generator(seed) {
  let state = seed + 0x6d2b79f5;
  const random = () => {
    state = state + 0x6d2b79f5 | 0;
    let t = Math.imul(state ^ state >>> 15, 1 | state);
    t ^= t + Math.imul(t ^ t >>> 7, 61 | t);
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
  const int = (low, high) => low + Math.floor(random() * (high - low + 1));
  const chance = p => random() < p;
  const pick = items => items[int(0, items.length - 1)];
  return { int, chance, pick, shuffle: items => items.map(x => [random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]) };
}

const NAMES = ["users", "posts", "boxes", "categories", "orders", "tags", "khách_hàng", "đơn_hàng", "a", "b", "audit-log",
  "warehouse_stock_movement", "x2", "branches", "dishes", "statuses"];
const TYPES = ["int", "uuid", "text", "text[]", "decimal(10,2)", "varchar(80)", "timestamp", "chuỗi", "double_precision"];
const COLUMNS = ["id", "name", "code", "title", "created_at", "tên", "mã", "description_of_the_item", "n"];
const LABELS = ["has", "writes", "owner", '"sorted into"', '""', '"đã đặt"', '"a|b: [c]"', "k0", '"thirteen char"',
  '"a much too long label"', "x"];
const COLOURS = ["blue", "green", "amber", "pink", "violet", "cyan", "orange", "slate"];
const LEFT = ["||", "|o", "}o", "}|"], RIGHT = ["o|", "||", "o{", "|{"];

function erd({ int, chance, pick, shuffle }) {
  const count = chance(0.03) ? 17 : chance(0.2) ? int(9, 16) : int(1, 8);
  const names = Array.from({ length: count }, (_, i) => i < NAMES.length ? NAMES[i] : `t${i}`);
  const order = chance(0.5) ? shuffle(names) : names;
  const fields = new Map(order.map(name => [name, []]));
  const add = (name, column, line) => fields.get(name).some(f => f[0] === column) || fields.get(name).push([column, line]);
  for (const name of order) {
    if (chance(0.8)) add(name, "id", "uuid id PK");
    for (let n = chance(0.02) ? 13 : int(0, 3); n > 0; n--) {
      const column = chance(0.85) ? pick(COLUMNS) : `f${n}`;
      const keys = chance(0.2) ? " " + pick(["PK", "FK", "UK", "pk", "PK, FK", "UK,PK"]) : "";
      const note = chance(0.08) ? pick([' "note"', ' "giá, 50%: a > b"', ' ""', ` "${"c".repeat(int(20, 34))}"`]) : "";
      add(name, column, `${pick(TYPES)} ${column}${keys}${note}`);
    }
  }
  const relations = [];
  const dense = chance(0.08);
  for (let n = dense ? int(10, 36) : int(0, count + 3); n > 0; n--) {
    let a = int(0, dense ? Math.min(2, count - 1) : count - 1), b = int(0, count - 1);
    if (a === b && !chance(0.02)) continue;
    if (a > b && !chance(0.02)) [a, b] = [b, a];
    const parent = names[a], child = names[b];
    let label = pick(LABELS);
    if (chance(0.75)) {
      const column = chance(0.8) ? `${chance(0.8) ? parent.replace(/s$/, "") : parent}_id` : `k${int(0, 5)}`;
      add(child, column, `uuid ${column} FK`);
      if (chance(0.3)) label = column;
    }
    const left = chance(0.7) ? "||" : pick(LEFT), right = chance(0.6) ? "o{" : pick(RIGHT);
    const [first, second] = chance(0.8) ? [parent, child] : [child, parent];
    relations.push(`${first}${chance(0.05) ? ":::amber" : ""} ${left}${chance(0.2) ? ".." : "--"}${right} ${second} : ${label}`);
  }
  const lines = ["erDiagram"];
  if (chance(0.4)) lines.push("direction LR");
  for (const name of order) {
    const title = chance(0.08) ? pick(['["Customer Accounts"]', "[Order]", `["${"T".repeat(int(24, 33))}"]`]) : "";
    const color = chance(0.1) ? `:::${COLOURS[int(0, 7)]}` : "";
    if (fields.get(name).length || chance(0.5)) {
      lines.push(`  ${name}${title}${color} {`, ...fields.get(name).map(f => `    ${f[1]}`), "  }");
    } else {
      lines.push(`  ${name}${title}${color}`);
    }
  }
  return [...lines, ...relations.map(line => `  ${line}`)];
}

const TEXTS = ["Start", "Paid?", "Ship it", "f(x)", "a-b_c.d, e", "Retry", "x".repeat(22), "x".repeat(23), ""];

function flow({ int, chance, pick }) {
  const count = chance(0.05) ? int(12, 13) : int(1, 8);
  const node = i => {
    if (!chance(0.5)) return `n${i}`;
    const [open, close] = pick([["[", "]"], ["(", ")"], ["([", "])"], ["{", "}"]]);
    const text = chance(0.8) ? pick(TEXTS.slice(0, 3)) : pick(TEXTS);
    const quoted = /[()]/.test(text) || chance(0.2) ? `"${text}"` : text;
    return `n${i}${open}${chance(0.6) ? text.slice(0, 3) || "a" : quoted}${close}${chance(0.1) ? `:::${COLOURS[int(0, 7)]}` : ""}`;
  };
  const lines = [`${chance(0.8) ? "flowchart" : "graph"} ${pick(["TD", "TB", "BT", "LR", "RL"])}`];
  for (let n = int(0, chance(0.1) ? 20 : count + 2); n > 0; n--) {
    let a = int(0, count - 1), b = int(0, count - 1);
    if (a === b && !chance(0.03)) continue;
    if (a > b && !chance(0.03)) [a, b] = [b, a];
    const label = chance(0.7) ? "yes" : pick(["no", "a b", "12345678", "123456789", "f", "a?"]);
    const arrow = pick(["-->", " --> ", `-->|${label}|`, ` -- ${label} --> `]);
    let line = `  ${node(a)}${arrow}${node(b)}`;
    if (chance(0.15) && b + 1 < count) line += ` --> ${node(b + 1)}`;
    lines.push(line);
  }
  if (chance(0.5)) lines.push(`  ${node(int(0, count - 1))}`);
  if (chance(0.1)) lines.push("  classDef blue,green fill:#fff");
  return lines;
}

// Characters that probe the parsers: marks, spaces, quotes and other scripts.
const NOISE = [..."[](){}|<>-.:;,\"'`\\/%#&*=+!?@^~_ \t\u00a0\u3000\ufeff\x85\u2028éđ名😀\u03011aoxLR"];
const LINES = ["direction TB", "direction BT", "%% note", "%%{init}%%", "classDef ochre fill", "style a fill:#f00",
  "subgraph one", "end", "}", "{", "one ||--o{ to : u.x", "a ||--o{ b : many", "a[a b]", "u.x {", "PK id"];

export function randomSource(seed) {
  const g = generator(seed);
  const lines = g.chance(0.65) ? erd(g) : flow(g);
  if (g.chance(0.35)) {
    for (let n = g.int(1, 2); n > 0; n--) {
      const at = g.int(0, lines.length - 1);
      const column = g.int(0, lines[at].length);
      const kind = g.int(0, 4);
      if (kind === 0) lines.splice(at, 0, lines[g.int(0, lines.length - 1)]);
      else if (kind === 1) lines.splice(at, 0, g.pick(LINES));
      else lines[at] = lines[at].slice(0, column) + (kind === 2 ? "" : g.pick(NOISE)) +
        lines[at].slice(column + (kind === 3 ? 0 : 1));
    }
  }
  return lines.join(g.chance(0.05) ? "\r\n" : "\n") + "\n";
}
