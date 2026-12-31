#!/usr/bin/env node
// diagram.tff: check and render Mermaid files. To render is to print the string the font draws.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { text } from "node:stream/consumers";
import { parseArgs } from "node:util";

import { compile, css, FILES, LINE_BREAK } from "./dsl.js";

const USAGE = `usage: diagram.tff render FILE|- [-o FILE] [--html]
                             print the text (font name on stderr), or a page with the font
       diagram.tff check FILE|-      print nothing, or the line that is wrong`;

function fail(message, status = 1) {
  console.error(message);
  process.exit(status);
}

// A font file of the package, as a data URL.
function embedded(name) {
  const file = join(import.meta.dirname, "..", "build", name);
  try {
    return `data:font/woff2;base64,${readFileSync(file, "base64")}`;
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    throw new Error(`${file} is missing: build the fonts with \`uv run -m fontc.build\``);
  }
}

// A page the font itself draws: the string as text, and the font inside, once for WebKit and once for the rest.
function page({ font, text }) {
  const file = FILES[font];
  const style = css(font, embedded(file), embedded(file.replace(/\.woff2$/, "-webkit.woff2")));
  return `<!doctype html>
<meta charset="utf-8">
<title>diagram</title>
<style>
${style}body { margin: 20px; background: #fff; }
pre { margin: 0; }
</style>
<pre class="${/class="([^"]+)"/.exec(style)[1]}">${text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</pre>
`;
}

let args;
try {
  args = parseArgs({
    allowPositionals: true,
    options: { output: { type: "string", short: "o" }, html: { type: "boolean" }, help: { type: "boolean", short: "h" } },
  });
} catch (error) {
  fail(`diagram.tff: ${error.message}\n${USAGE}`, 2);
}
const { values: { output, html, help }, positionals: [command, file, ...extra] } = args;
if (help) {
  console.log(USAGE);
  process.exit();
}
if (!["render", "check"].includes(command) || file === undefined || extra.length ||
    (command !== "render" && (output !== undefined || html))) {
  fail(USAGE, 2);
}

let source;
try {
  source = file === "-" ? await text(process.stdin) : readFileSync(file, "utf8");
} catch (error) {
  fail(`diagram.tff: ${error.message}`);
}

let compiled;
try {
  compiled = compile(source);
} catch (error) {
  if (!error.line) throw error;
  const line = source.split(LINE_BREAK)[error.line - 1] ?? "";
  fail(`${file === "-" ? "<stdin>" : file}: ${error.message}\n  ${error.line} | ${line}`);
}

if (command === "render") {
  try {
    const written = html ? page(compiled) : `${compiled.text}\n`;
    if (output === undefined) process.stdout.write(written);
    else writeFileSync(output, written);
  } catch (error) {
    fail(`diagram.tff: ${error.message}`);
  }
  if (!html) console.error(compiled.font);
}
