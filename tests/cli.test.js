// node --test. The --html test needs the built fonts: uv run -m fontc.build.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";

import { compile } from "../src/dsl.js";

const root = join(import.meta.dirname, "..");
const read = name => readFileSync(join(root, name), "utf8");
const folder = mkdtempSync(join(tmpdir(), "diagram.tff-"));
after(() => rmSync(folder, { recursive: true }));

const run = (args, input) => spawnSync(process.execPath, [join(root, "src", "cli.js"), ...args],
  { cwd: root, input, encoding: "utf8", maxBuffer: 1 << 26 });
const ok = (args, input) => {
  const { status, stdout, stderr } = run(args, input);
  assert.deepEqual([status, stderr], [0, ""]);
  return stdout;
};

test("render prints the string the font draws, and the font name on stderr", () => {
  const source = read("examples/checkout.mmd");
  const { font, text } = compile(source);
  for (const [file, input] of [["examples/checkout.mmd"], ["-", source]]) {
    const { status, stdout, stderr } = run(["render", file], input);
    assert.deepEqual([status, stdout, stderr], [0, `${text}\n`, `${font}\n`]);
  }
  const out = join(folder, "out.txt");
  assert.equal(run(["render", "-", "-o", out], source).stdout, "");
  assert.equal(readFileSync(out, "utf8"), `${text}\n`);
});

test("errors name the line and leave stdout empty", () => {
  assert.equal(ok(["check", "examples/checkout.mmd"]), "");
  const file = join(folder, "bad.mmd");
  writeFileSync(file, "erDiagram\r\n\r  subgraph x\n");
  for (const command of ["check", "render"]) {
    const { status, stdout, stderr } = run([command, file]);
    assert.deepEqual([status, stdout], [1, ""]);
    assert.ok(stderr.startsWith(`${file}: line 3: expected`), stderr);
    assert.ok(stderr.endsWith("\n  3 |   subgraph x\n"), stderr);
  }
  assert.match(run(["check", "-"], "pie\n").stderr, /^<stdin>: line 1: .*\n  1 \| pie\n$/);
  assert.equal(run(["check", join(folder, "none.mmd")]).status, 1);
});

test("wrong usage exits 2", () => {
  for (const args of [[], ["draw", "a.mmd"], ["compile", "a"], ["check"], ["check", "a", "b"],
    ["check", "a", "-o", "b"], ["check", "a", "--html"], ["render", "a", "--nope"]]) {
    const { status, stdout } = run(args);
    assert.deepEqual([status, stdout], [2, ""], args.join(" "));
  }
});

test("render --html writes a page that the font draws", () => {
  const source = "examples/checkout.mmd";
  const page = ok(["render", source, "--html"]);
  const { text } = compile(read(source));
  assert.ok(page.includes(`<pre class="diagram-flow">${text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</pre>`));
  assert.match(page, /url\("data:font\/woff2;base64,/);
  assert.match(page, /@supports \(font: -apple-system-body\) \{\n  @font-face .*url\("data:font\/woff2;base64,/);
  assert.doesNotMatch(page, /<svg|<script/);
  const file = join(folder, "out.html");
  assert.equal(ok(["render", source, "--html", "-o", file]), "");
  assert.equal(readFileSync(file, "utf8"), page);
});
