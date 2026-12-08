export function frameCells(perContext, threshold, reference) {
  const contexts = Object.keys(perContext);
  const frames = [...new Set(contexts.flatMap(c => Object.keys(perContext[c] ?? {})))];
  const cells = frames.map(frame => {
    let holds = 0, fails = 0;
    for (const c of contexts) {
      const v = perContext[c]?.[frame];
      if (v === null || v === undefined) continue;
      if (v >= threshold) holds++; else fails++;
    }
    const counted = holds + fails;
    const value = contexts.length === 1 ? perContext[contexts[0]]?.[frame] ?? null : null;
    return { frame, holds, fails, counted, share: counted ? holds / counted : null, value, reference: frame === reference };
  });
  return { contexts: contexts.length, threshold, reference, frames, cells };
}

function splitFrame(name) {
  const comma = name.indexOf(", ");
  if (comma > 0) return [name.slice(0, comma), name.slice(comma + 2)];
  const space = name.indexOf(" ");
  if (space > 0) return [name.slice(0, space), name.slice(space + 1)];
  return null;
}

export function gridShape(frames) {
  if (frames.length < 4) return null;
  const parts = frames.map(splitFrame);
  if (parts.some(p => p === null)) return null;
  const rows = [...new Set(parts.map(p => p[0]))];
  const cols = [...new Set(parts.map(p => p[1]))];
  if (rows.length < 2 || cols.length < 2 || rows.length * cols.length !== frames.length) return null;
  const at = new Map(frames.map((f, k) => [parts[k].join("\u0000"), f]));
  if (at.size !== frames.length) return null;
  return { rows, cols, frame: (r, c) => at.get(`${r}\u0000${c}`) ?? null };
}

export const cellState = cell => cell.counted === 0 ? "none" : cell.share === 1 ? "holds" : cell.share === 0 ? "fails" : "mixed";

const percent = v => `${Math.round(v * 100)}%`;

export function cellText(cell, contexts) {
  if (cell.counted === 0) return "–";
  if (contexts === 1 && cell.value !== null) return Math.abs(cell.value) >= 100 ? String(Math.round(cell.value)) : cell.value.toFixed(2);
  return percent(cell.share);
}

export function cellTitle(cell, contexts, noun = "contexts") {
  const head = `${cell.frame}${cell.reference ? " (reference frame)" : ""}: `;
  if (cell.counted === 0) return `${head}no value`;
  if (contexts === 1) return `${head}${cell.value} — ${cell.holds ? "holds" : "fails"}`;
  return `${head}holds in ${cell.holds} of ${cell.counted} ${noun}`;
}

export function frameGridElement(grid, { noun = "contexts", doc = document } = {}) {
  const make = (tag, text, cls) => {
    const node = doc.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const wrap = make("figure", null, "frame-grid");
  const byFrame = new Map(grid.cells.map(c => [c.frame, c]));
  const cellNode = (cell, tag = "td") => {
    const node = make(tag, cellText(cell, grid.contexts), `fg-cell fg-${cellState(cell)}${cell.reference ? " fg-ref" : ""}`);
    node.title = cellTitle(cell, grid.contexts, noun);
    if (cell.share !== null) node.style.setProperty("--share", String(cell.share));
    return node;
  };
  const shape = gridShape(grid.frames);
  if (shape) {
    const table = wrap.appendChild(make("table"));
    const head = table.appendChild(make("tr"));
    head.append(make("th", ""));
    for (const c of shape.cols) head.append(make("th", c));
    for (const r of shape.rows) {
      const row = table.appendChild(make("tr"));
      row.append(make("th", r));
      for (const c of shape.cols) row.append(cellNode(byFrame.get(shape.frame(r, c))));
    }
  } else {
    const strip = wrap.appendChild(make("div", null, "fg-strip"));
    for (const cell of grid.cells) {
      const item = strip.appendChild(make("div", null, "fg-item"));
      item.append(make("span", cell.frame, "fg-label"), cellNode(cell, "span"));
    }
  }
  const caption = grid.contexts === 1 ? `Each cell is a frame and its value; green holds (at least ${grid.threshold}), red fails.`
    : `Each cell is a frame: in how many of the ${grid.contexts} ${noun} the claim holds (at least ${grid.threshold}).`;
  wrap.append(make("figcaption", `${caption} Outlined: the reference frame.`, "dim"));
  return wrap;
}
