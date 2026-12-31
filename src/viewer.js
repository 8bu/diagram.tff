// A pan and zoom box for a diagram on a page: no dependencies, no build step.
//
//   import { viewer } from "./viewer.js";
//   for (const pre of document.querySelectorAll('pre[class^="diagram-"]')) viewer(pre);
//
// `viewer(pre)` puts a <pre class="diagram-…">STRING</pre> into a bordered box.
// Chromium and Firefox keep the page text and zoom it by its font size. WebKit
// (Safari, every browser on iOS) drops the font's GPOS y offsets in page text,
// not in canvas text, so there the box draws on a canvas. `drawInWebKit(pre)` is
// that canvas alone, without the box.

const webkit = () => navigator.vendor === "Apple Computer, Inc.";
// iOS leaves a canvas of more than 4096 x 4096 pixels blank.
const MAX_CANVAS_AREA = 4096 * 4096;
const PAD = 16;          // CSS px around the diagram in the box
const MARGIN = 256;      // CSS px drawn around the visible part of the box
const MIN_SIZE = 4;      // font sizes in px
const MAX_SIZE = 320;

const STYLE = `
:where(.diagram-viewer) { position: relative; height: var(--viewer-height, 24rem); overflow: hidden;
  border: 1px solid var(--viewer-border, #d5dae3); border-radius: var(--viewer-radius, 8px);
  background: var(--viewer-background, #fff); }
:where(.diagram-viewer-view) { position: absolute; inset: 0; display: flex; overflow: auto; padding-bottom: 44px;
  cursor: grab; touch-action: pan-x pan-y; }
:where(.diagram-viewer-view.dragging) { cursor: grabbing; }
:where(.diagram-viewer-sheet) { position: relative; flex: none; margin: auto; overflow: hidden; }
.diagram-viewer-sheet > * { position: absolute; }
.diagram-viewer-sheet > pre { margin: 0; padding: 0; border: 0; overflow: visible; max-width: none;
  background: none; line-height: normal; }
:where(.diagram-viewer-bar) { position: absolute; right: 8px; bottom: 8px; display: flex; gap: 4px;
  font: 13px/1 system-ui, sans-serif; }
:where(.diagram-viewer-bar button) { min-width: 32px; height: 32px; padding: 0 8px; cursor: pointer; font: inherit;
  color: var(--viewer-color, #28253d); background: var(--viewer-button, #fff);
  border: 1px solid var(--viewer-border, #d5dae3); border-radius: 6px; }
:where(.diagram-viewer :focus-visible) { outline: 2px solid var(--viewer-focus, #2563eb); outline-offset: -2px; }
`;

// Load the font of `pre` and find the pixels its text paints, in em: a font's
// line box holds the largest diagram, so only the paint says how large this one is.
async function measure(pre) {
  const style = getComputedStyle(pre), px = parseFloat(style.fontSize), family = style.fontFamily;
  const text = pre.textContent;
  await document.fonts.load(`${px}px ${family}`, text);
  // One line holds the diagram: the others give it its height.
  const lines = text.split("\n"), line = lines.find(l => l.length > 1), lead = lines.indexOf(line);
  // Measured small, off screen.
  const EM = 12, edge = 2 * EM;
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const setFont = context => {
    context.font = `${EM}px ${family}`;
    context.fontKerning = "normal";  // else Chromium shapes word by word and breaks the diagram
  };
  setFont(probe);
  const box = probe.measureText(line), tall = box.fontBoundingBoxAscent + box.fontBoundingBoxDescent;
  const ascent = lead * tall + box.fontBoundingBoxAscent;  // from the top of the text to the baseline
  const w = Math.ceil(box.width) + 2 * edge, h = Math.ceil(lines.length * tall) + 2 * edge;
  probe.canvas.width = w;
  probe.canvas.height = h;
  setFont(probe);  // resizing resets the context
  probe.fillText(line, edge, edge + ascent);
  const { data } = probe.getImageData(0, 0, w, h);
  let left = w, top = h, right = 0, bottom = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      if (!data[4 * (y * w + x) + 3]) continue;
      left = Math.min(left, x);
      right = Math.max(right, x + 1);
      top = Math.min(top, y);
      bottom = y + 1;
    }
  }
  probe.canvas.width = probe.canvas.height = 0;  // free the pixels
  return { px, family, line, left: (left - edge) / EM, top: (top - edge) / EM, width: (right - left) / EM,
    height: (bottom - top) / EM, ascent: ascent / EM };
}

// Paint the diagram at font size `size`, `pad` in from the corner of a canvas
// that shows the `width` x `height` CSS pixels from (x, y) of the drawing.
function paint(canvas, ink, size, pad, color, x, y, width, height) {
  const scale = Math.min(devicePixelRatio, Math.sqrt(MAX_CANVAS_AREA / (width * height)));
  canvas.width = Math.floor(width * scale);  // also clears the canvas
  canvas.height = Math.floor(height * scale);
  Object.assign(canvas.style, { width: width + "px", height: height + "px" });
  // Drawn on the CPU, to keep a phone's GPU out of it: one iPhone filled every glyph's bounding box.
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.setTransform(scale, 0, 0, scale, -x * scale, -y * scale);
  pen.font = `${size}px ${ink.family}`;
  pen.fontKerning = "normal";
  pen.fillStyle = color;
  pen.fillText(ink.line, pad - ink.left * size, pad + (ink.ascent - ink.top) * size);
}

function picture(pre) {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", pre.getAttribute("aria-label") ?? "diagram");
  return canvas;
}

// Replace a diagram with a canvas of the drawing, in WebKit only. The canvas is
// as large as the drawing at the font size of the <pre>, plus `pad` CSS pixels,
// and is transparent; the page sizes and scrolls it.
export async function drawInWebKit(pre, pad = 8) {
  if (!webkit()) return;
  // The collapsed text overflows the <pre>; WebKit leaves that paint behind when
  // the <pre> goes, so it is clipped first.
  pre.style.overflow = "hidden";
  const color = getComputedStyle(pre).color;
  const ink = await measure(pre);
  const canvas = picture(pre);
  paint(canvas, ink, ink.px, pad, color, 0, 0, ink.width * ink.px + 2 * pad, ink.height * ink.px + 2 * pad);
  pre.replaceWith(canvas);
}

function element(tag, name, parent) {
  const made = parent.appendChild(document.createElement(tag));
  if (name) made.className = name;
  return made;
}

// Put the diagram `pre` into a box that pans and zooms. It starts fitted to the
// width, at most at the font size of the <pre>, which the box calls 100 %.
// Resolves to { element, refresh }: the box, and a redraw for a canvas after the
// page changes the diagram's colour.
export async function viewer(pre, { label = pre.getAttribute("aria-label") ?? "diagram" } = {}) {
  if (!document.querySelector("style[data-diagram-viewer]")) {
    // First in the head, so that the page's rules win.
    const sheet = document.createElement("style");
    sheet.dataset.diagramViewer = "";
    sheet.textContent = STYLE;
    document.head.prepend(sheet);
  }
  pre.style.overflow = "hidden";  // see `drawInWebKit`
  const ink = await measure(pre);
  pre.style.overflow = "";

  const box = document.createElement("div");
  box.className = "diagram-viewer";
  pre.before(box);
  const view = element("div", "diagram-viewer-view", box);
  view.tabIndex = 0;
  view.setAttribute("role", "region");
  view.setAttribute("aria-label", `${label}, pan and zoom: arrow keys scroll, plus and minus zoom, 0 fits`);
  const sheet = element("div", "diagram-viewer-sheet", view);
  let canvas = null;
  if (webkit()) {
    canvas = picture(pre);
    canvas.className = pre.className;  // the CSS colour of the diagram
    pre.remove();
    sheet.append(canvas);
  } else {
    sheet.append(pre);
  }

  const bar = element("div", "diagram-viewer-bar", box);
  const button = (text, name, act) => {
    const made = element("button", "", bar);
    made.type = "button";
    made.textContent = text;
    made.setAttribute("aria-label", name);
    made.title = name;
    made.addEventListener("click", act);
    return made;
  };

  let size = ink.px, manual = false;

  // The canvas covers only the visible part of the drawing, and a margin.
  function draw() {
    if (!canvas || !view.clientWidth) return;
    const x = view.scrollLeft - sheet.offsetLeft, y = view.scrollTop - sheet.offsetTop;
    const left = Math.max(0, x - MARGIN), top = Math.max(0, y - MARGIN);
    const width = Math.min(sheet.offsetWidth, x + view.clientWidth + MARGIN) - left;
    const height = Math.min(sheet.offsetHeight, y + view.clientHeight + MARGIN) - top;
    paint(canvas, ink, size, PAD, getComputedStyle(canvas).color, left, top, width, height);
    Object.assign(canvas.style, { left: left + "px", top: top + "px" });
  }

  // The size at which the diagram is as wide as the box.
  const fitted = () => Math.min(ink.px, (view.clientWidth - 2 * PAD) / ink.width);

  function zoomTo(next) {
    size = Math.max(Math.min(MIN_SIZE, fitted()), Math.min(MAX_SIZE, next));
    percent.textContent = Math.round(100 * size / ink.px) + "%";
    // Rounded down, so that a fitted diagram has no scrollbar.
    sheet.style.width = Math.floor(ink.width * size + 2 * PAD) + "px";
    sheet.style.height = Math.floor(ink.height * size + 2 * PAD) + "px";
    if (canvas) return draw();
    Object.assign(pre.style, { fontSize: size + "px", left: PAD - ink.left * size + "px",
      top: PAD - ink.top * size + "px" });
  }

  function fit() {
    manual = false;
    if (view.clientWidth <= 2 * PAD) return;  // not shown yet
    zoomTo(fitted());
    // A scrollbar that the new height brought takes width.
    zoomTo(fitted());
    view.scrollTo(0, 0);
  }

  // The point of the diagram under a screen point, in em.
  function pointAt(clientX, clientY) {
    const at = sheet.getBoundingClientRect();
    return [(clientX - at.left - PAD) / size, (clientY - at.top - PAD) / size];
  }

  // Zoom by hand to `next`, with the diagram's `point` at a screen point.
  function zoomAround(next, point, clientX, clientY) {
    manual = true;
    zoomTo(next);
    const at = sheet.getBoundingClientRect();
    view.scrollBy(at.left + PAD + point[0] * size - clientX, at.top + PAD + point[1] * size - clientY);
  }

  // Zoom about the middle of the box.
  function step(factor) {
    const at = view.getBoundingClientRect();
    const x = at.left + at.width / 2, y = at.top + at.height / 2;
    zoomAround(size * factor, pointAt(x, y), x, y);
  }

  button("−", "Zoom out", () => step(0.8));
  const percent = button("100%", "Actual size", () => step(ink.px / size));
  button("+", "Zoom in", () => step(1.25));
  button("Fit", "Fit to width", fit);

  box.addEventListener("keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;  // the browser's own zoom
    const act = { "+": () => step(1.25), "=": () => step(1.25), "-": () => step(0.8), 0: fit }[event.key];
    if (!act) return;
    event.preventDefault();
    act();
  });

  // Ctrl or cmd + wheel; a trackpad pinch arrives as this too, except in Safari.
  // A plain wheel scrolls the box, and the page at its ends.
  view.addEventListener("wheel", event => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    const delta = event.deltaY * (event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16 : 1);
    const factor = Math.exp(-Math.max(-25, Math.min(25, delta)) / 100);
    zoomAround(size * factor, pointAt(event.clientX, event.clientY), event.clientX, event.clientY);
  }, { passive: false });

  // Two fingers zoom; one finger pans by native scrolling.
  let pinch = null;
  const fingers = ([a, b]) => ({ x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2,
    spread: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) });
  view.addEventListener("touchstart", event => {
    if (event.touches.length !== 2) return;
    const { x, y, spread } = fingers(event.touches);
    pinch = { spread, size, point: pointAt(x, y) };
  }, { passive: true });
  view.addEventListener("touchmove", event => {
    if (!pinch || event.touches.length !== 2) return;
    event.preventDefault();
    const { x, y, spread } = fingers(event.touches);
    zoomAround(pinch.size * spread / pinch.spread, pinch.point, x, y);
  }, { passive: false });
  for (const type of ["touchend", "touchcancel"]) {
    view.addEventListener(type, event => {
      if (event.touches.length < 2) pinch = null;
    });
  }

  // Safari reports a trackpad pinch as gesture events. iOS sends them beside the
  // touch events, which already zoom.
  let gesture = null;
  view.addEventListener("gesturestart", event => {
    event.preventDefault();
    gesture = { size, point: pointAt(event.clientX, event.clientY) };
  });
  view.addEventListener("gesturechange", event => {
    event.preventDefault();
    if (!pinch) zoomAround(gesture.size * event.scale, gesture.point, event.clientX, event.clientY);
  });

  // Drag with the mouse to pan. Touch pans by native scrolling.
  let drag = null;
  view.addEventListener("pointerdown", event => {
    if (event.pointerType !== "mouse" || event.button !== 0) return;
    const at = view.getBoundingClientRect();
    // On a scrollbar.
    if (event.clientX - at.left >= view.clientWidth || event.clientY - at.top >= view.clientHeight) return;
    event.preventDefault();  // no text selection
    view.focus({ preventScroll: true });
    view.setPointerCapture(event.pointerId);
    view.classList.add("dragging");
    drag = { x: event.clientX + view.scrollLeft, y: event.clientY + view.scrollTop };
  });
  view.addEventListener("pointermove", event => {
    if (drag) view.scrollTo(drag.x - event.clientX, drag.y - event.clientY);
  });
  view.addEventListener("lostpointercapture", () => {
    drag = null;
    view.classList.remove("dragging");
  });

  if (canvas) {
    view.addEventListener("scroll", draw, { passive: true });
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
  }
  let width = 0;
  new ResizeObserver(() => {
    if (view.offsetWidth !== width && !manual) fit();
    else draw();
    width = view.offsetWidth;
  }).observe(view);
  fit();
  return { element: box, refresh: draw };
}
