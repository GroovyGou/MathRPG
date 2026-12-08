import { codepointCompare } from "./engine.js";

export function layout(model, { width = 640, row = 64, pad = 28 } = {}) {
  const n = model.names.length;
  const layers = new Map();
  for (let i = 0; i < n; i++) {
    const r = model.rank[i];
    if (!layers.has(r)) layers.set(r, []);
    layers.get(r).push(i);
  }
  const top = Math.max(0, ...layers.keys());
  const tops = new Set(model.worlds.values());
  const nodes = new Array(n);
  for (const [r, members] of layers) {
    members.sort((a, b) => codepointCompare(model.names[a], model.names[b]));
    const step = (width - 2 * pad) / members.length;
    members.forEach((i, k) => {
      nodes[i] = { index: i, name: model.names[i], rank: r, x: pad + step * (k + 0.5), y: pad + (top - r) * row, top: tops.has(i) };
    });
  }
  const edges = [];
  for (let i = 0; i < n; i++) for (const j of model.down(i)) edges.push({ from: i, to: j });
  return { nodes, edges, width, height: 2 * pad + top * row };
}

export function toggleUse(data, from, to) {
  const copy = JSON.parse(JSON.stringify(data));
  const place = copy.places[from];
  const entry = Array.isArray(place) ? (copy.places[from] = { uses: place }) : place;
  const uses = entry.uses ?? (entry.uses = []);
  const k = uses.indexOf(to);
  if (k >= 0) uses.splice(k, 1); else uses.push(to);
  return copy;
}

export function addPlace(data, name) {
  if (name in data.places) return data;
  const copy = JSON.parse(JSON.stringify(data));
  copy.places[name] = { uses: [] };
  return copy;
}

export function removePlace(data, name) {
  const copy = JSON.parse(JSON.stringify(data));
  delete copy.places[name];
  for (const [key, place] of Object.entries(copy.places)) {
    if (Array.isArray(place)) copy.places[key] = place.filter(u => u !== name);
    else if (place.uses) place.uses = place.uses.filter(u => u !== name);
  }
  if (copy.worlds) {
    for (const [w, top] of Object.entries(copy.worlds)) if (top === name) delete copy.worlds[w];
    if (!Object.keys(copy.worlds).length) delete copy.worlds;
  }
  return copy;
}
