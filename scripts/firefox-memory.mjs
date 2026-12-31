// How much memory installed Firefox takes for a page, on macOS:
//
//   node scripts/firefox-memory.mjs https://8bu.dev/diagram.tff/
//
// Runs Firefox with a throwaway profile over WebDriver BiDi: loads the page,
// takes a viewport and a full-page snapshot (the path of tab previews and
// screenshots, where a COLR version 0 font costs gigabytes) and scrolls to the
// end. Prints the footprint of the process tree after each step, and kills
// Firefox and exits with status 1 when it passes 4 GB. FIREFOX sets the binary.
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const CAP = 4096;  // MB
const PORT = 9333;
const url = process.argv[2];
if (!url) {
  console.error("usage: node scripts/firefox-memory.mjs URL");
  process.exit(2);
}

const profile = mkdtempSync(join(tmpdir(), "firefox-memory-"));
writeFileSync(join(profile, "user.js"), `user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
`);
const firefox = spawn(process.env.FIREFOX ?? "/Applications/Firefox.app/Contents/MacOS/firefox",
  ["-no-remote", "-profile", profile, "--remote-debugging-port", String(PORT), "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function processes() {
  const rows = execFileSync("ps", ["-Ao", "pid=,ppid="], { encoding: "utf8" }).trim().split("\n")
    .map(line => line.trim().split(/\s+/).map(Number));
  const ids = new Set([firefox.pid]);
  for (let grew = true; grew;) {
    grew = false;
    for (const [id, parent] of rows) {
      if (ids.has(parent) && !ids.has(id)) grew = Boolean(ids.add(id));
    }
  }
  return ids;
}

let peak = 0, step = "start";

async function finish(status) {
  for (const id of processes()) {
    try { process.kill(id, "SIGKILL"); } catch { /* already gone */ }
  }
  await sleep(1000);
  rmSync(profile, { recursive: true, force: true });
  console.log(`peak ${peak} MB`);
  process.exit(status);
}

// The footprint of the whole tree, in MB, as Activity Monitor counts it.
function footprint() {
  const ids = processes(), unit = { B: 1 / 1048576, K: 1 / 1024, M: 1, G: 1024 };
  let total = 0;
  const top = execFileSync("top", ["-l", "1", "-stats", "pid,mem"], { encoding: "utf8" });
  for (const [, id, value, suffix] of top.matchAll(/^(\d+)\s+([\d.]+)([BKMG])/gm)) {
    if (ids.has(Number(id))) total += value * unit[suffix];
  }
  total = Math.round(total);
  peak = Math.max(peak, total);
  if (total > CAP) {
    console.log(`over ${CAP} MB at ${step}: ${total} MB`);
    finish(1);
  }
  return total;
}
setInterval(footprint, 1000);
setTimeout(() => { console.log(`no answer at ${step}`); finish(1); }, 120_000);

let socket;
for (let tries = 0; tries < 60 && !socket; tries++) {
  await sleep(500);
  socket = await new Promise(resolve => {
    const opening = new WebSocket(`ws://127.0.0.1:${PORT}/session`);
    opening.onopen = () => resolve(opening);
    opening.onerror = () => resolve(null);
  });
}
const pending = new Map();
let last = 0;
socket.onmessage = event => {
  const message = JSON.parse(event.data);
  pending.get(message.id)?.(message);
};
const send = (method, params) => new Promise((resolve, reject) => {
  pending.set(++last, message => message.type === "error" ? reject(new Error(message.message)) : resolve(message.result));
  socket.send(JSON.stringify({ id: last, method, params }));
});

await send("session.new", { capabilities: {} });
const [{ context }] = (await send("browsingContext.getTree", {})).contexts;
const snapshot = origin => send("browsingContext.captureScreenshot", { context, origin });
const steps = {
  load: () => send("browsingContext.navigate", { context, url, wait: "complete" }),
  snapshot: () => snapshot("viewport"),
  "full-page snapshot": () => snapshot("document"),
  scroll: () => send("script.evaluate", { target: { context }, awaitPromise: true, expression: `(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += 300) {
      scrollTo(0, y);
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  })()` }),
};
try {
  for (const [name, run] of Object.entries(steps)) {
    step = name;
    await run();
    await sleep(3000);
    console.log(`${name}: ${footprint()} MB`);
  }
} catch (error) {
  console.log(`${step} failed: ${error.message}`);
  await finish(1);
}
await finish(0);
