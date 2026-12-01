export const WIDTH = 10;
export const FRAMES = Object.freeze([5, 20]);
export const ENTRY_NAMES = 3;
export const MIN_SHARE = 0.01;
export const UNKNOWN = "unknown";
const MAX_PAIRS = 10;
const ROWS = 10;
const repository = new URL("../../", import.meta.url);
const sources = { worlds: "rank/anatomy-worlds.json", rh: "rank/anatomy-rh.json" };
const loaded = new Map();

const compare = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

function peaks(ids, ranks, folderOf, width) {
  const cells = new Map();
  for (const i of ids) {
    const key = `${Math.floor(ranks[i] / width)}\u0000${folderOf[i]}`;
    cells.set(key, (cells.get(key) ?? 0) + 1);
  }
  const best = new Map();
  for (const [key, count] of cells) {
    const cut = key.indexOf("\u0000"), band = Number(key.slice(0, cut)), folder = key.slice(cut + 1);
    const prior = best.get(folder);
    if (!prior || count > prior[1] || (count === prior[1] && band < prior[0])) best.set(folder, [band, count]);
  }
  return new Map([...best].map(([folder, [band]]) => [folder, [band * width, band * width + width - 1]]));
}

function reversedPairs(base, other, folders) {
  const out = [];
  for (const a of folders) for (const b of folders) {
    const ca = base.get(a)[0] + base.get(a)[1], cb = base.get(b)[0] + base.get(b)[1];
    const oa = other.get(a)[0] + other.get(a)[1], ob = other.get(b)[0] + other.get(b)[1];
    if (ca < cb && oa > ob) out.push([a, b]);
  }
  return out.sort((x, y) => compare(x[0], y[0]) || compare(x[1], y[1]));
}

export function closureOf(down, tops) {
  const seen = new Set(tops), todo = [...seen];
  while (todo.length) for (const u of down[todo.pop()] ?? []) {
    if (!seen.has(u)) {
      seen.add(u);
      todo.push(u);
    }
  }
  return [...seen].sort((a, b) => a - b);
}

export function measureAnatomy({ names, ranks, down, folders }, tops, { width = WIDTH, frames = FRAMES,
  entryNames = ENTRY_NAMES, minShare = MIN_SHARE, show = () => true } = {}) {
  if (width < 1 || frames.some(w => w < 1)) throw new Error("band widths must be at least 1");
  const ids = closureOf(down, tops);
  const folderOf = new Map(ids.map(i => [i, folders?.[i] || UNKNOWN]));
  const folderArray = [];
  for (const i of ids) folderArray[i] = folderOf.get(i);
  const band = i => Math.floor(ranks[i] / width);
  const keyOf = i => `${band(i)}\u0000${folderOf.get(i)}`;
  const cells = new Map(), blockEntries = new Map(), folderEntries = new Map();
  const add = (map, key, value) => {
    if (!map.has(key)) map.set(key, new Set());
    map.get(key).add(value);
  };
  for (const v of ids) {
    const kv = keyOf(v);
    cells.set(kv, (cells.get(kv) ?? 0) + 1);
    for (const u of down[v] ?? []) {
      const ku = keyOf(u);
      if (ku === kv) continue;
      add(blockEntries, ku, v);
      if (folderOf.get(u) !== folderOf.get(v)) add(folderEntries, folderOf.get(u), v);
    }
  }
  const byRank = (a, b) => ranks[a] - ranks[b] || compare(names[a], names[b]);
  const listed = entries => {
    const chosen = [];
    let hidden = 0;
    for (const i of [...entries].sort(byRank)) {
      if (!show(names[i])) hidden++;
      else if (chosen.length < entryNames) chosen.push(names[i]);
    }
    return [chosen, hidden];
  };
  const total = ids.length;
  const perFolder = new Map(), lowest = new Map(), highest = new Map();
  for (const i of ids) {
    const f = folderOf.get(i), r = ranks[i];
    perFolder.set(f, (perFolder.get(f) ?? 0) + 1);
    lowest.set(f, Math.min(lowest.get(f) ?? r, r));
    highest.set(f, Math.max(highest.get(f) ?? r, r));
  }
  const peakOf = new Map([width, ...frames].map(w => [w, peaks(ids, ranks, folderArray, w)]));
  const base = peakOf.get(width);
  const folderRows = [...perFolder].sort((a, b) => b[1] - a[1] || compare(a[0], b[0])).map(([f, count]) => {
    const [chosen, hidden] = listed(folderEntries.get(f) ?? new Set());
    const row = { folder: f, places: count, lowest: lowest.get(f), highest: highest.get(f), peak: [...base.get(f)],
      entries: folderEntries.get(f)?.size ?? 0, entry_names: chosen };
    if (hidden) row.entries_not_named = hidden;
    return row;
  });
  const blocks = [...cells].map(([key, count]) => {
    const cut = key.indexOf("\u0000");
    return { b: Number(key.slice(0, cut)), folder: key.slice(cut + 1), count, key };
  }).sort((x, y) => x.b - y.b || y.count - x.count || compare(x.folder, y.folder)).map(({ b, folder, count, key }) => {
    const entries = blockEntries.get(key) ?? new Set();
    const [chosen, hidden] = listed(entries);
    const row = { band: [b * width, b * width + width - 1], folder, places: count, entries: entries.size,
      entry_names: chosen };
    if (hidden) row.entries_not_named = hidden;
    return row;
  });
  const major = [...perFolder].filter(([, c]) => c / total >= minShare).map(([f]) => f);
  const orderAt = w => major.slice().sort((a, b) => peakOf.get(w).get(a)[0] - peakOf.get(w).get(b)[0] ||
    perFolder.get(b) - perFolder.get(a) || compare(a, b));
  const frameRows = {};
  for (const w of frames) {
    const pairs = reversedPairs(base, peakOf.get(w), major);
    frameRows[String(w)] = { reversed: pairs.length, pairs: pairs.slice(0, MAX_PAIRS),
      order: orderAt(w).map(f => [f, ...peakOf.get(w).get(f)]) };
  }
  return {
    tops: tops.map(t => names[t]), top_rank: Math.max(...tops.map(t => ranks[t])), places: total, width,
    bands: new Set(ids.map(band)).size, min_share: minShare,
    order: orderAt(width).map(f => [f, ...base.get(f)]),
    frames: frameRows, survives: Object.values(frameRows).every(r => r.reversed === 0),
    folders: folderRows, blocks,
  };
}

export function normaliseAnatomy(data) {
  if (!data) return null;
  const blocks = (data.blocks ?? []).map(row => Array.isArray(row) ?
    { band: [row[0], row[0] + data.width - 1], folder: row[1], places: row[2], entries: row[3] } : row);
  return { ...data, blocks };
}

async function readJSON(path, fetcher) {
  if (!loaded.has(path)) {
    loaded.set(path, fetcher(new URL(path, repository)).then(response => response.ok ? response.json() : null)
      .catch(() => null));
  }
  return loaded.get(path);
}

export async function loadWorldAnatomy(worldId, fetcher = globalThis.fetch) {
  if (!worldId) return null;
  if (worldId === "rh") {
    const data = await readJSON(sources.rh, fetcher);
    return data?.format === "mathrpg-anatomy/1" ? { ...normaliseAnatomy(data), source: "rh" } : null;
  }
  const data = await readJSON(sources.worlds, fetcher);
  const entry = data?.format === "mathrpg-anatomy-worlds/1" ? data.worlds?.[worldId] : null;
  return entry ? { ...normaliseAnatomy(entry), source: "worlds", rule: data.folder } : null;
}

const isMapPlace = node => !node.gateway && !["bedrock", "axiom", "anchor"].includes(node.role);
const mapFolder = node => node.group || (node.name.includes(".") ? node.name.split(".")[0] : "(no namespace)");

export function worldTops(world) {
  const tops = world.nodes.flatMap((node, i) => isMapPlace(node) && /^top/.test(node.role ?? "") ? [i] : []);
  if (tops.length) return tops;
  let best = -1;
  world.nodes.forEach((node, i) => {
    if (isMapPlace(node) && (best < 0 || node.rank > world.nodes[best].rank)) best = i;
  });
  return best < 0 ? [] : [best];
}

export function mapAnatomy(world, tops = worldTops(world)) {
  if (!tops.length) return null;
  const { nodes } = world;
  const down = nodes.map((node, i) => isMapPlace(node) ? world.down[i].filter(j => j !== i && isMapPlace(nodes[j])) : []);
  return measureAnatomy({ names: nodes.map(n => n.name), ranks: nodes.map(n => n.rank ?? 0), down,
    folders: nodes.map(mapFolder) }, tops);
}

const number = value => Number(value).toLocaleString("en");
const count = (value, word) => `${number(value)} ${word}${value === 1 ? "" : "s"}`;

function frameText(data) {
  const widths = Object.keys(data.frames ?? {});
  if (!widths.length) return "";
  if (data.survives) return `Frame check: the order of the main folders (by their fullest band) is the same with bands of ${widths.join(" and ")} ranks.`;
  const parts = widths.filter(w => data.frames[w].reversed).map(w => {
    const pair = data.frames[w].pairs?.[0];
    return `with bands of ${w}, ${data.frames[w].reversed} pair${data.frames[w].reversed === 1 ? "" : "s"} swap` +
      (pair ? ` (${pair[0]} and ${pair[1]})` : "");
  });
  return `Frame check: the order of the main folders depends on the band width: ${parts.join("; ")}.`;
}

export function anatomyLines(data, note = "") {
  if (!data) return ["No proof anatomy for this map."];
  const lines = [`${count(data.places, "place")} under ${data.tops.slice(0, 2).join(", ")}${data.tops.length > 2 ? " …" : ""}; ` +
    `top rank ${data.top_rank}; bands of ${data.width} ranks.`, frameText(data)];
  for (const row of data.folders.slice(0, ROWS)) {
    lines.push(`  ${row.folder}: ${count(row.places, "place")}, ranks ${row.lowest}–${row.highest}, fullest ` +
      `${row.peak[0]}–${row.peak[1]}, ${count(row.entries, "entry point")}` +
      (row.entry_names?.length ? ` (first: ${row.entry_names.join(", ")})` : ""));
  }
  if (data.folders.length > ROWS) lines.push(`  … ${data.folders.length - ROWS} more folders`);
  if (note) lines.push(note);
  return lines;
}

export function anatomyNote(data, scope) {
  if (scope === "map") return "Inside this map only: the places drawn here, with each place's district (or the first part of its name) " +
    "as its folder. The world's Proof anatomy tab counts the whole closure.";
  if (data?.source === "rh") return "Exact: each place's folder is its real module, measured on the formalisation's " +
    "main pin (1,010,172 places). Mathlib folders are named; the project's own modules are named only for the parts " +
    "that hold a place of the longest chain, the rest are counted together. Entry points are named only when they " +
    "are places of the longest chain or of Mathlib.";
  return "Exact: the whole closure in Mathlib's tables, each place's folder from its module (Mathlib.Algebra, Core for " +
    "Lean and its libraries).";
}

export function anatomyView(doc, data, note) {
  const box = doc.createElement("div");
  box.className = "anatomy";
  const say = (tag, text, className) => {
    const element = doc.createElement(tag);
    element.textContent = text;
    if (className) element.className = className;
    box.append(element);
    return element;
  };
  if (!data) {
    say("p", "No proof anatomy for this map.", "dim");
    return box;
  }
  say("p", `${count(data.places, "place")} ${data.places === 1 ? "stands" : "stand"} under ${data.tops.slice(0, 2).join(", ")}` +
    `${data.tops.length > 2 ? ` and ${data.tops.length - 2} more tops` : ""} (top rank ${data.top_rank}). ` +
    `Bands of ${data.width} ranks; ${count(data.folders.length, "folder")}.`);
  const frame = frameText(data);
  if (frame) say("p", frame, "dim");
  const table = doc.createElement("table");
  const head = table.createTHead().insertRow();
  for (const title of ["Folder", "Places", "Ranks", "Fullest band", "Comes in through"]) {
    const cell = doc.createElement("th");
    cell.scope = "col";
    cell.textContent = title;
    head.append(cell);
  }
  const body = table.createTBody();
  for (const row of data.folders.slice(0, ROWS)) {
    const tr = body.insertRow();
    const hidden = row.entries_not_named ? `; ${number(row.entries_not_named)} not named` : "";
    for (const text of [row.folder, number(row.places), `${row.lowest}–${row.highest}`, `${row.peak[0]}–${row.peak[1]}`,
      `${count(row.entries, "place")}${row.entry_names?.length ? `: ${row.entry_names.join(", ")}` : ""}${hidden}`]) {
      tr.insertCell().textContent = text;
    }
  }
  box.append(table);
  if (data.folders.length > ROWS) say("p", `… ${data.folders.length - ROWS} more folders.`, "dim");
  const details = doc.createElement("details"), summary = doc.createElement("summary");
  summary.textContent = "By band";
  details.append(summary);
  const bands = new Map();
  for (const block of data.blocks) {
    const key = block.band[0];
    if (!bands.has(key)) bands.set(key, []);
    bands.get(key).push(block);
  }
  const list = doc.createElement("ul");
  for (const [lo, blocks] of [...bands].sort((a, b) => b[0] - a[0])) {
    const item = doc.createElement("li"), total = blocks.reduce((sum, b) => sum + b.places, 0);
    item.textContent = `${lo}–${lo + data.width - 1}: ${number(total)} · ` + blocks.slice(0, 3)
      .map(b => `${b.folder} ${number(b.places)}${b.entries ? ` (${number(b.entries)} in)` : ""}`).join(" · ");
    list.append(item);
  }
  details.append(list);
  box.append(details);
  if (note) say("p", note, "dim");
  return box;
}
