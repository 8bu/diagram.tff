// Colour the Mermaid source of the five diagram types for the playground editor.
// `highlight(source)` is HTML with the same text, each token in a span of class
// `t-KIND`. It only marks: dsl.js says what is valid.

const KEYWORDS = {
  flowchart: "direction classDef class style",
  state: "state as note direction classDef class style",
  sequence: "participant actor as note over left right of loop alt opt par else and end autonumber activate deactivate",
  class: "class cssClass direction note classDef style",
  er: "direction classDef class style",
};
for (const kind in KEYWORDS) KEYWORDS[kind] = new Set(KEYWORDS[kind].split(" "));
const HEADERS = { flowchart: "flowchart", graph: "flowchart", "stateDiagram-v2": "state", stateDiagram: "state",
  sequenceDiagram: "sequence", classDiagram: "class", "classDiagram-v2": "class", erDiagram: "er" };

// Each rule is [kind, pattern]; the first that matches at a place wins. A kind
// per capture group makes one pattern several tokens.
const rules = list => list.map(([kind, pattern]) => [kind, new RegExp(pattern, "yu")]);
const COMMON = rules([
  ["s", `"[^"]*"?`],
  ["l", `:::[\\p{L}\\p{N}_-]+`],
  ["d", `\\b(?:TD|TB|BT|LR|RL)\\b`],
]);
const RULES = {
  flowchart: rules([
    [["a", "s", "a"], `(--|==|-\\.)(\\s+[^|>\\-=.\\s][^\\n]*?\\s*)(-->|---|==>|===|\\.->|\\.-)`],
    ["a", `[<xo](?=-{2}|={2}|-\\.)(?:-{2,}[-xo>]|={2,}[=xo>]|-?\\.+-[xo>]?)|-{2,}[-xo>]|={2,}[=xo>]|-?\\.+-[xo>]?|&`],
    ["s", `\\|[^|]*\\|?`],
    ["s", `(?<=[\\p{L}\\p{N}_])(?:\\[\\(.*?\\)\\]|\\(\\[.*?\\]\\)|\\(\\(\\(.*?\\)\\)\\)|\\(\\(.*?\\)\\)|\\{\\{.*?\\}\\}|\\[\\[.*?\\]\\]|` +
      `\\[(?:"[^"]*"|[^\\]])*\\]|\\((?:"[^"]*"|[^)])*\\)|\\{(?:"[^"]*"|[^}])*\\}|>[^\\]]*\\])`],
  ]),
  state: rules([
    ["a", `-->`],
    ["t", `<<[^>]*>>|\\[\\[\\w+\\]\\]`],
    ["n", `\\[\\*\\]`],
    [["", "s"], `(:)(?!::)(.*)`],
  ]),
  sequence: rules([
    ["a", `(?:-->>|->>|-->|->|--x|-x|--\\)|-\\))[+-]?`],
    [["", "s"], `(:)(.*)`],
  ]),
  class: rules([
    ["t", `<<[^>]*>>|~[^~]*~`],
    ["a", `"[^"]*"(?=\\s*(?:<\\||\\*|o|<|\\(\\))?(?:--|\\.\\.))|(?<=(?:--|\\.\\.)(?:\\|>|\\*|o|>|\\(\\))?\\s*)"[^"]*"`],
    ["a", `(?:<\\||\\*|o(?=--|\\.\\.)|<|\\(\\))?(?:--|\\.\\.)(?:\\|>|\\*|o(?![\\p{L}\\p{N}_])|>|\\(\\))?`],
    [["", "s"], `(:)(?!::)(.*)`],
  ]),
  er: rules([
    ["a", `(?:\\|o|\\|\\||\\}o|\\}\\|)(?:--|\\.\\.)(?:o\\||\\|\\||o\\{|\\|\\{)`],
    ["y", `\\b(?:PK|FK|UK|pk|fk|uk)\\b`],
    [["", "s"], `(:)(?!::)(.*)`],
  ]),
};
// `classDef name styles` and `class a,b name`, outside a class diagram.
const CLASSED = /^(\s*)(classDef|class)(\s+)(\S+)(?:(\s+)([\p{L}\p{N}_-]+)(\s*;?\s*))?(.*)$/u;
const WORD = /[\p{L}\p{N}_]+/yu;
// A line of a block: a column of an entity, a member of a class.
const ATTRIBUTE = /^(\s*)([^\s"}%]+)(\s+)([^\s"]+)(.*)$/u;
const MEMBER = /^(\s*)([+\-#~]?)(.*?)(\s*)$/u;

const escape = text => text.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
const span = (kind, text) => !text ? "" : kind ? `<span class="t-${kind}">${escape(text)}</span>` : escape(text);

// The tokens of a statement, or of a part of one, of a diagram of `kind`.
function scan(line, kind) {
  const classed = kind !== "class" && CLASSED.exec(line);
  if (classed) {
    const [, indent, keyword, gap, first, then = "", name = "", end = "", rest] = classed;
    const tail = keyword === "class" ? gap + first.replace(/[^,]+/g, id => span("n", id)) + then + span("l", name) + escape(end + rest)
      : gap + span("l", first) + then + escape(name + end + rest);
    return indent + span("k", keyword) + tail;
  }
  let html = "", plain = "", at = 0;
  const put = (name, text) => {
    html += span("", plain) + span(name, text);
    plain = "";
    at += text.length;
  };
  const list = [...(RULES[kind] ?? []), ...COMMON];
  next: while (at < line.length) {
    for (const [name, pattern] of list) {
      pattern.lastIndex = at;
      const match = pattern.exec(line);
      if (!match?.[0]) continue;
      if (Array.isArray(name)) name.forEach((each, i) => put(each, match[i + 1]));
      else put(name, match[0]);
      continue next;
    }
    WORD.lastIndex = at;
    const word = WORD.exec(line)?.[0];
    if (word) {
      const known = KEYWORDS[kind]?.has(kind === "sequence" ? word.toLowerCase() : word);
      const keyword = known && (word === "as" || /^\s*(?:(?:note|left|right|participant|actor|state)\b.*)?$/i.test(line.slice(0, at)));
      put(keyword ? "k" : "n", word);
    } else {
      plain += line[at++];
    }
  }
  return html + span("", plain);
}

export function highlight(source) {
  let kind = "", block = false;
  return source.split("\n").map(line => {
    const text = line.trim();
    if (text.startsWith("%%")) return span("c", line);
    if (!kind) {
      const header = /^(\s*)(\S+)(.*)$/.exec(line);
      if (!header) return escape(line);
      kind = HEADERS[header[2]] ?? "other";
      return header[1] + span("k", header[2]) + scan(header[3], kind);
    }
    if (block) {
      if (text.startsWith("}")) {
        block = false;
        return scan(line, kind);
      }
      if (kind === "er") {
        const column = ATTRIBUTE.exec(line);
        if (!column) return scan(line, kind);
        const [, indent, type, gap, name, rest] = column;
        return indent + span("t", type) + gap + span("n", name) + scan(rest, kind);
      }
      if (text.startsWith("<<")) return scan(line, kind);
      const [, indent, visibility, member, tail] = MEMBER.exec(line);
      // `Type name`, `name(args) Type` or `name: Type`.
      const parts = /^([^\s(]+)(\s+)([^(]+)$/u.exec(member) ?? [];
      const method = /^([^(]*)(\(.*\))(.*)$/u.exec(member);
      const body = method ? span("n", method[1]) + escape(method[2]) + span("t", method[3])
        : parts.length ? span("t", parts[1]) + parts[2] + span("n", parts[3]) : span("n", member);
      return indent + visibility + body + tail;
    }
    if ((kind === "er" || kind === "class") && text.endsWith("{")) block = true;
    return scan(line, kind);
  }).join("\n");
}
