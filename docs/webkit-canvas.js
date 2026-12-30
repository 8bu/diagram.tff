// WebKit (Safari, every browser on iOS) drops the font's GPOS y offsets in page
// text, not in canvas text. `drawInWebKit(pre)` replaces a
// <pre class="diagram-…">STRING</pre> with a canvas of the drawing, and does
// nothing in other engines. Keep the CSS of the diagram: the canvas takes the
// font, size and colour of the <pre>.
//
// The canvas is as large as the drawing at that font size, plus `pad` CSS pixels,
// and is transparent. The page sizes, scrolls and colours it: it does not shrink
// to fit, and does not follow later changes of the font size.
export async function drawInWebKit(pre, pad = 8) {
  if (navigator.vendor !== "Apple Computer, Inc.") return;
  // The collapsed text overflows the <pre>; WebKit leaves that paint behind when
  // the <pre> goes, so it is clipped first.
  pre.style.overflow = "hidden";
  const style = getComputedStyle(pre), px = parseFloat(style.fontSize);
  const font = (size) => `${size}px ${style.fontFamily}`;
  const text = pre.textContent;
  await document.fonts.load(font(px), text);
  const lines = text.split("\n"), line = lines.find((l) => l.length > 1), lead = lines.indexOf(line);
  // Measure the painted pixels at a small size: the line box is much larger than the diagram.
  const EM = 12, edge = 2 * EM;
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const setFont = (c, size) => { c.font = font(size); c.fontKerning = "normal"; };
  setFont(probe, EM);
  const box = probe.measureText(line), tall = box.fontBoundingBoxAscent + box.fontBoundingBoxDescent;
  const ascent = lead * tall + box.fontBoundingBoxAscent;
  const w = Math.ceil(box.width) + 2 * edge, h = Math.ceil(lines.length * tall) + 2 * edge;
  probe.canvas.width = w; probe.canvas.height = h; setFont(probe, EM);
  probe.fillText(line, edge, edge + ascent);
  const { data } = probe.getImageData(0, 0, w, h);
  let left = w, top = h, right = 0, bottom = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!data[4 * (y * w + x) + 3]) continue;
    left = Math.min(left, x); right = Math.max(right, x + 1); top = Math.min(top, y); bottom = y + 1;
  }
  const width = ((right - left) / EM) * px + 2 * pad, height = ((bottom - top) / EM) * px + 2 * pad;
  // iOS leaves a canvas above 4096 x 4096 pixels blank.
  const scale = Math.min(devicePixelRatio, Math.sqrt((4096 * 4096) / (width * height)));
  const canvas = document.createElement("canvas");
  canvas.width = Math.floor(width * scale); canvas.height = Math.floor(height * scale);
  Object.assign(canvas.style, { width: width + "px", height: height + "px" });
  const pen = canvas.getContext("2d");
  pen.scale(scale, scale); setFont(pen, px); pen.fillStyle = style.color;
  pen.fillText(line, pad - ((left - edge) / EM) * px, pad + (ascent / EM - (top - edge) / EM) * px);
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", pre.getAttribute("aria-label") ?? "diagram");
  pre.replaceWith(canvas);
}
