"""dsl.js for the Python font build and tests, run in one Node process."""
import json
import subprocess
from functools import cache
from pathlib import Path

from .schema import Field, Table

_SERVE = """
import { createInterface } from "node:readline";
import * as dsl from "./src/dsl.js";
const calls = {
  compile: source => dsl.compile(source).text,
  error: source => { try { dsl.compile(source); return null; } catch (e) { return { line: e.line, error: e.message }; } },
  separatePorts: dsl.separatePorts,
  padding: dsl.padding,
  flowPadding: dsl.flowPadding,
  compiled: dsl.compile,
  css: ([font, url]) => dsl.css(font, url),
  lineHeight: () => dsl.LINE_HEIGHT,
  geometry: ([name, ...args]) => args.length ? dsl.geometry[name](...args) : dsl.geometry[name],
  limit: name => dsl.limits[name],
  labelLimits: keys => keys.map(dsl.limits.labelLimit),
  accepted: ([name, chars]) => chars.filter(c => dsl.limits[name].test(c)),
};
for await (const line of createInterface({ input: process.stdin })) {
  const [call, argument] = JSON.parse(line);
  console.log(JSON.stringify(calls[call](argument)));
}
"""


@cache
def _node():
    # It exits when its input closes, with this process.
    return subprocess.Popen(["node", "--input-type=module", "-e", _SERVE], cwd=Path(__file__).parent.parent,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")


def call(name, argument):
    node = _node()
    node.stdin.write(json.dumps([name, argument]) + "\n")
    node.stdin.flush()
    answer = node.stdout.readline()
    assert answer, f"node stopped on {name}"
    return json.loads(answer)


def compile_source(source):
    """The font's string, without what `compile` adds for a page: padding, line breaks, non-breaking spaces."""
    return max(call("compile", source).split("\n"), key=len).rstrip("\u200b").replace("\xa0", " ")


def text_of(source):
    """The text to paste."""
    return call("compile", source)


def padded(text):
    """A top-down string as `compile` pads it."""
    return text + call("padding", text)


def padded_flow(text):
    """A flowchart string as `compile` pads it."""
    return text + call("flowPadding", text)


def separate_ports(tables):
    tables = [{"name": t.name, "color": t.color, "fields": [vars(f) for f in t.fields]} for t in tables]
    return [Table(t["name"], tuple(Field(**{**f, "ref": f["ref"] and tuple(f["ref"])}) for f in t["fields"]),
                  t["color"])
            for t in call("separatePorts", tables)]
