import { atlasRoadDistance, atlasRoadInView, bounds } from "./camera.js";
import { atlasScene, SceneCache, read } from "./scene.js";

const repository = new URL("../../", import.meta.url);
const families = {
  ivt: { label: "IVT", area: "Analysis", colour: "#578bd4" },
  reciprocity: { label: "Reciprocity", area: "Number theory", colour: "#ca8e3b" },
  flt: { label: "FLT", area: "Number theory", colour: "#ca8e3b" },
  rh: { label: "Riemann hypothesis", area: "Number theory", colour: "#ca8e3b" },
};

export async function loadLegacyAtlas() {
  const data = await read(new URL("topology/atlas.json", repository), true);
  if (data.format !== "mathrpg-atlas/1") throw new Error("Unsupported atlas format.");
  return atlasModel(data);
}

export async function loadAtlas() {
  const [data, catalogue, manifest, legacy, islands] = await Promise.all([
    read(new URL("topology/atlas-large.json", repository), true),
    read(new URL("topology/catalogue.json", repository), true),
    read(new URL("worlds/manifest.json", repository), true),
    loadLegacyAtlas(),
    read(new URL("topology/atlas-islands.json", repository), true),
  ]);
  return withIslands(largeAtlasModel(data, catalogue, manifest, legacy), islands);
}

export const ATLAS_HUBS = Object.freeze(["ivt", "reciprocity"]);
export const ATLAS_HEIGHT = 160;

export function withIslands(atlas, islands) {
  if (islands?.format !== "mathrpg-atlas-islands/1") throw new Error("Unsupported atlas islands format.");
  atlas.islands = new Map(Object.entries(islands.groupings).map(([key, grouping]) => [key, {
    key, label: grouping.label, regions: grouping.regions }]));
  for (const region of atlas.catalogue) {
    if (!region.position) continue;
    region.islands = {};
    for (const [key, grouping] of Object.entries(islands.groupings)) {
      const at = grouping.worlds[region.id];
      if (at) region.islands[key] = at;
    }
    const statement = islands.statement[region.id];
    region.statementRank = statement?.rank ?? null;
    region.folder = statement?.folder ?? null;
  }
  return atlas;
}

export function atlasRoadChoice(atlas, perWorld) {
  if (perWorld === "all" || perWorld === Infinity) return null;
  const chosen = new Set(), byWorld = new Map();
  for (const road of atlas.roads) {
    if (ATLAS_HUBS.includes(road.a) || ATLAS_HUBS.includes(road.b)) continue;
    for (const [world, other] of [[road.a, road.b], [road.b, road.a]]) {
      const list = byWorld.get(world) ?? [];
      list.push([road, other]);
      byWorld.set(world, list);
    }
  }
  for (const list of byWorld.values()) {
    list.sort(([a, x], [b, y]) => b.count - a.count || (x < y ? -1 : x > y ? 1 : 0));
    for (const [road] of list.slice(0, perWorld)) chosen.add(road);
  }
  return chosen;
}

export const compassColours = new Map([
  ["Mathlib.Algebra", "#b37239"], ["Core", "#766aad"], ["Mathlib.Order", "#367bac"],
  ["Mathlib.Data", "#427e63"], ["Mathlib.CategoryTheory", "#a55680"],
]);

function largeAtlasModel(data, catalogue, manifest, legacy) {
  if (data.format !== "mathrpg-atlas/2" || catalogue.format !== "mathrpg-catalogue/1" ||
      manifest.format !== "mathrpg-worlds/1") throw new Error("Unsupported catalogue atlas format.");
  const sources = new Map(manifest.worlds.map(({ id, scene }) => [id, scene]));
  const entries = new Map(catalogue.worlds.map(world => [world.id, world]));
  const regions = new Map(), roads = [], gates = new Map();
  for (const record of data.regions) {
    const { id, kind, position, size, dominant_area } = record;
    const entry = entries.get(id), scene = sources.get(id);
    const reference = kind === "scene" ? entry.source.file : scene;
    const source = reference && /^(?:worlds|topology)\/[\w-]+-world-3d\.html$/.test(reference) ?
      new URL(reference, repository) : null;
    const title = entry.title;
    regions.set(id, { id, kind, position, source, title, label: families[id]?.label ?? title,
      searchTitle: title.toLowerCase(), places: size, median_rank: position?.height,
      area: dominant_area, colour: compassColours.get(record.compass?.group) ?? "#908779",
      statement: kind === "statement" ? entry.places[0] : null });
  }
  // Keep the separately pinned preview and old gateway addresses reachable by their legacy routes.
  for (const [id, region] of legacy.regions) if (!regions.has(id)) regions.set(id, region);
  for (const [id, list] of legacy.gates) gates.set(id, [...list]);
  for (const pair of data.gateways) {
    const [a, b] = pair.worlds;
    if (!pair.gateways.length || !regions.get(a)?.source || !regions.get(b)?.source) continue;
    roads.push({ a, b, playable: true, count: pair.gateway_count, gateways: pair.gateways });
    for (const [from, to] of [[a, b], [b, a]]) {
      const list = gates.get(from) ?? [];
      for (const gate of pair.gateways) {
        const key = JSON.stringify(["catalogue", a, b, gate.name]);
        // Old addresses name the destination and gateway. Preserve the legacy key for overlaps.
        if (!legacy.gates.get(from)?.some(old => old.to === to && old.name === gate.name &&
            legacy.gates.get(to)?.some(reverse => reverse.key === old.key))) {
          list.push({ ...gate, to, destination: regions.get(to).label, key });
        }
      }
      gates.set(from, list);
    }
  }
  // layout: how the positions were made (world/catalogue.py: method, eigenvalues, stress1), for Map facts.
  return { regions, roads, gates, catalogue: [...entries.keys()].map(id => regions.get(id)), legacy, layout: data.layout,
    cache: new SceneCache(4, id => atlasScene(regions.get(id))) };
}

export function searchWorlds(atlas, title) {
  const query = title.trim().toLowerCase();
  return atlas.catalogue.filter(region => region.searchTitle.includes(query));
}

// A world that world/gateways.py measured from a closure (`source` is `closure:NAME`) has no scene in atlas.json, but
// the game draws it from its own scene file. The atlas's numbers for it (places, ranks, gateways) stay those of the
// closure; only the map to draw comes from here. FLT: PNat.pow_add_pow_ne_pow is a place of this scene.
export const closureScenes = new Map([["flt", "topology/flt-world-3d.json"]]);

export function atlasModel(data) {
  // The first occurrence supplies a world's stats and pin. Later pins can contribute preview roads.
  const regions = new Map(), roads = [], gates = new Map(), seen = new Set();
  for (const { name: environment, worlds, pairs } of data.environments) {
    for (const [id, world] of Object.entries(worlds)) {
      if (regions.has(id)) continue;
      const file = String(world.source).startsWith("closure:") ? closureScenes.get(id) : world.source;
      const source = /^(?!.*\.\.)[\w/-]+\.(?:html|json)$/.test(file) ? new URL(file, repository) : null;
      regions.set(id, { id, environment, ...world,
        source, ...(families[id] || { label: id, area: "Unclassified", colour: "#908779" }) });
    }
    for (const pair of pairs) {
      const [a, b] = pair.worlds;
      const key = JSON.stringify([...pair.worlds].sort());
      if (!pair.gateway_count || seen.has(key)) continue;
      seen.add(key);
      const playable = pair.worlds.every(id => regions.get(id)?.environment === environment && regions.get(id).source);
      roads.push({ a, b, environment, playable, count: pair.gateway_count, gateways: pair.gateways });
      if (!playable) continue;
      for (const [from, to] of [[a, b], [b, a]]) {
        const list = gates.get(from) || [];
        for (const gate of pair.gateways) {
          list.push({ ...gate, to, destination: regions.get(to).label,
            key: JSON.stringify([environment, key, gate.name]) });
        }
        gates.set(from, list);
      }
    }
  }
  return { regions, roads, gates };
}

export function sceneWorld(atlas, source, scene, embedded) {
  if (source) return atlas.regions.has(source) ? source : null;
  if (!embedded || scene.root === "intermediate_value_Icc") return "ivt";
  return [...atlas.regions.values()].find(region => region.label === scene.root)?.id ?? null;
}

export function gatewayScene(scene, world, atlas, kinds = new Map()) {
  const gates = atlas?.gates.get(world);
  if (!gates?.length) return scene;
  const byName = new Map(scene.nodes.map(node => [node.name, node]));
  const { center, span } = bounds(scene.nodes, scene.nodes.map((_, id) => id));
  // Both shipped exports use a linear height scale. Ignore bedrock and synthetic district anchors.
  const ranked = scene.nodes.find(node => node.rank > 0 && node.y > 0 && !["anchor", "bedrock"].includes(node.role));
  const scale = ranked ? ranked.y / ranked.rank : 1;
  const nodes = gates.map(gate => {
    const original = byName.get(gate.name);
    const direct = (gate.stood_on_directly_by?.[world]?.places || []).map(name => byName.get(name)).filter(Boolean);
    const nearest = (gate.stood_on_through?.[world]?.nearest || []).map(name => byName.get(name)).filter(Boolean);
    const anchors = direct.length ? direct : original ? [original] : nearest;
    // A trimmed scene can omit the shared declaration. Give these gate markers distinct
    // positions without adding foundations or treating MDS coordinates as travel distances.
    let x = center[0], z = center[2];
    if (anchors.length) {
      x = anchors.reduce((sum, node) => sum + node.x, 0) / anchors.length;
      z = anchors.reduce((sum, node) => sum + node.z, 0) / anchors.length;
    } else if (gate.in_world) {
      let hash = 0;
      for (let i = 0; i < gate.key.length; i++) hash = Math.imul(hash, 31) + gate.key.charCodeAt(i) | 0;
      const angle = (hash >>> 0) / 2 ** 32 * 2 * Math.PI;
      x += 0.18 * span * Math.cos(angle);
      z += 0.18 * span * Math.sin(angle);
    }
    const kind = kinds.get(gate.key) || original?.kind ||
      (/^(top\d*|chain|result)$/.test(original?.role) ? "theorem" : original?.role);
    if (kind) kinds.set(gate.key, kind);
    return { name: gate.name, address: `Gate to ${gate.destination}: ${gate.name}`,
      rank: gate.rank, x, y: gate.rank * scale, z,
      role: kind || "gate", kind, gateway: gate, info: `Gate to ${gate.destination}` };
  });
  return { ...scene, nodes: [...scene.nodes, ...nodes] };
}

export function gatewayRoute(trail, next, gate, returning = false) {
  return returning ? trail.slice(0, -1) : [...trail, { world: next, gate }];
}

export function atlasURL(href, world = null, place = null) {
  const url = new URL(href);
  for (const key of ["atlas", "scene", "raid", "place"]) url.searchParams.delete(key);
  if (world) url.searchParams.set("scene", world);
  else url.searchParams.set("atlas", "");
  url.hash = place ? "p=" + encodeURIComponent(place) : "";
  return url;
}

export function atlasLayout(atlas, width, height) {
  const regions = [...atlas.regions.values()], maximum = Math.max(1, ...regions.map(region => region.median_rank));
  const unit = Math.min(4, width / (regions.length * 30));
  const diameter = places => 56 + unit * Math.log2(1 + places);
  const padding = Math.max(0, ...regions.map(region => diameter(region.places) / 2)) + 12;
  const columns = new Map(regions.map((region, i) => [region.id, {
    ...region, x: width * (i + 0.5) / regions.length,
    y: height - padding - Math.max(0, height - 2 * padding) * region.median_rank / maximum,
    size: diameter(region.places),
  }]));
  const roads = atlas.roads.map(road => ({ ...road, from: columns.get(road.a), to: columns.get(road.b),
    width: 2 + 3 * Math.log2(1 + road.count) }));
  return { regions: [...columns.values()], roads };
}

export function atlasRoadDescription(atlas, { a, b, gateways, count }) {
  const names = gateways.map(gate => gate.name).join(" · ");
  return `${atlas.regions.get(a).label} ↔ ${atlas.regions.get(b).label} · ` +
    `${count} ${count === 1 ? "gateway" : "gateways"} · ${names}`;
}

export function atlasRoadButton(atlas, road, inspect) {
  const description = atlasRoadDescription(atlas, road);
  const button = document.createElement("button");
  button.className = "atlas-road";
  button.setAttribute("aria-label", description);
  button.onfocus = button.onclick = () => inspect(road, description);
  return button;
}

// Two fixed budgets: regions and roads share one, the preview points of nearby worlds have their own. With one shared
// budget the points (all near the middle of the view when zoomed in) pushed the roads out, so most roads vanished
// as soon as a preview loaded (28.11). Regions and roads together are 1,223 in the catalogue atlas: all fit.
export const ATLAS_BUDGET = 1536;
export const ATLAS_POINT_BUDGET = 1536;

export function atlasLOD(level, distance) {
  if (distance <= (level === 2 ? 65 : 50)) return 2;
  return distance <= (level ? 155 : 125) ? 1 : 0;
}

// A bounded max heap: it keeps the `budget` nearest entries offered to it.
class NearestHeap {
  constructor(budget) {
    this.items = Array(budget).fill(null);
    this.distances = new Float64Array(budget);
    this.budget = budget;
    this.count = 0;
  }

  keep(item, distance) {
    if (!this.budget) return;
    if (this.count === this.budget) {
      if (distance >= this.distances[0]) return;
      this.items[0] = item;
      this.distances[0] = distance;
      this.sift(0, this.count);
      return;
    }
    let index = this.count++;
    this.items[index] = item;
    this.distances[index] = distance;
    while (index > 0) {
      const parent = (index - 1) >> 1;
      if (this.distances[parent] >= distance) break;
      this.swap(parent, index);
      index = parent;
    }
  }

  // Sort in place, nearest first, for a deterministic draw and hit order.
  sort() {
    for (let last = this.count - 1; last > 0; last--) {
      this.swap(0, last);
      this.sift(0, last);
    }
  }

  sift(root, count) {
    for (let child = root * 2 + 1; child < count; child = root * 2 + 1) {
      if (child + 1 < count && this.distances[child + 1] > this.distances[child]) child++;
      if (this.distances[root] >= this.distances[child]) break;
      this.swap(root, child);
      root = child;
    }
  }

  swap(a, b) {
    const item = this.items[a], distance = this.distances[a];
    this.items[a] = this.items[b];
    this.distances[a] = this.distances[b];
    this.items[b] = item;
    this.distances[b] = distance;
  }
}

export class AtlasFrame {
  constructor(atlas, budget = ATLAS_BUDGET, pointBudget = ATLAS_POINT_BUDGET, grouping = null) {
    this.atlas = atlas;
    this.regions = atlas.catalogue.filter(region => region.position).map(region => ({
      region, x: 0, y: 0, radius: 2 + 0.72 * Math.log2(1 + region.places), level: 0,
      height: Math.max(0, region.statementRank ?? 0),
    }));
    const tallest = Math.max(1, ...this.regions.map(item => item.height));
    for (const item of this.regions) item.lift = item.height / tallest * ATLAS_HEIGHT;
    this.byId = new Map(this.regions.map(item => [item.region.id, item]));
    this.roads = [];
    for (const road of atlas.roads) {
      const from = this.byId.get(road.a), to = this.byId.get(road.b);
      if (from && to) this.roads.push({ road, from, to, stroke: 0.35 + 0.20 * Math.log2(1 + road.count) });
    }
    this.choice = null;
    this.arrange(grouping);
    // `items[0 … count)` is what this frame draws: the regions and roads (nearest first), then the preview points
    // (nearest first). `distances` are those of the regions and roads.
    this.main = new NearestHeap(budget);
    this.points = new NearestHeap(pointBudget);
    this.distances = this.main.distances;
    this.items = Array(budget + pointBudget).fill(null);
    this.budget = budget;
    this.pointBudget = pointBudget;
    this.count = 0;
    this.nearby = Array(3).fill(null);
    this.nearbyDistances = new Float64Array(this.nearby.length);
  }

  arrange(grouping) {
    const islands = grouping && this.atlas.islands?.get(grouping);
    this.grouping = islands ? grouping : null;
    for (const item of this.regions) {
      const at = islands && item.region.islands?.[grouping];
      const point = at ?? item.region.position;
      item.x = point.x * 1000;
      item.y = -point.y * 1000;
      item.island = at?.region ?? null;
    }
    for (const item of this.roads) {
      const { from, to } = item, dx = to.x - from.x, dy = to.y - from.y;
      Object.assign(item, { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2, length: Math.hypot(dx, dy),
        angle: Math.atan2(dy, dx), across: Boolean(from.island && from.island !== to.island) });
    }
    this.islands = islands ? islands.regions.map(island => ({ island, x: island.x * 1000, y: -island.y * 1000,
      radius: island.radius * 1000 })) : [];
    const xs = this.regions.map(item => item.x), ys = this.regions.map(item => item.y);
    for (const island of this.islands) xs.push(island.x - island.radius, island.x + island.radius);
    for (const island of this.islands) ys.push(island.y - island.radius, island.y + island.radius);
    const left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys);
    this.mapWidth = right - left + 100;
    this.mapHeight = bottom - top + 100;
    this.centerX = (left + right) / 2;
    this.centerY = (top + bottom) / 2;
  }

  showRoads(perWorld) {
    this.choice = atlasRoadChoice(this.atlas, perWorld);
  }

  // extent: the flat [width, height] that holds the whole view when the map is tilted (3D), for culling.
  update(width, height, x, y, scale, previews = null, focusId = null, extent = null) {
    const previousCount = this.count, main = this.main, near = this.points;
    main.count = near.count = 0;
    this.nearby.fill(null);
    this.nearbyDistances.fill(Infinity);
    const hw = (extent?.[0] ?? width) / (2 * scale), hh = (extent?.[1] ?? height) / (2 * scale);
    const altitude = Math.min(width, height) * 0.4 / scale;
    const drawRange = Math.max(Math.max(hw, hh), Math.hypot(hw, hh) * (altitude < 125 ? 0.88 : 1));
    const limit = drawRange * drawRange;
    for (let i = 0; i < this.regions.length; i++) {
      const item = this.regions[i];
      const dx = item.x - x, dy = item.y - y;
      const distance = dx * dx + dy * dy;
      const radius = Math.max((item.region.kind === "statement" ? 5 : 2) / scale, item.radius);
      item.level = atlasLOD(item.level, Math.sqrt(distance + altitude * altitude));
      if (Math.abs(dx) > hw + radius || Math.abs(dy) > hh + radius ||
          distance > (drawRange + radius) ** 2) continue;
      main.keep(item, distance);
      item.detail = false;
      if (!item.level || !item.region.source) continue;
      for (let i = 0; i < this.nearby.length; i++) {
        const other = this.nearbyDistances[i];
        if (distance > other || (distance === other && item.region.id !== focusId)) continue;
        for (let j = this.nearby.length - 1; j > i; j--) {
          this.nearby[j] = this.nearby[j - 1];
          this.nearbyDistances[j] = this.nearbyDistances[j - 1];
        }
        this.nearby[i] = item;
        this.nearbyDistances[i] = distance;
        break;
      }
    }
    for (let i = 0; i < this.roads.length; i++) {
      const item = this.roads[i];
      if (this.choice && !this.choice.has(item.road) && item.road.a !== focusId && item.road.b !== focusId) continue;
      const ax = item.from.x - x, ay = item.from.y - y, bx = item.to.x - x, by = item.to.y - y;
      const distance = atlasRoadDistance(ax, ay, bx, by);
      const bleed = 2 / scale;
      if (distance <= limit && atlasRoadInView(ax, ay, bx, by, -hw - bleed, -hh - bleed, hw + bleed, hh + bleed)) {
        main.keep(item, distance);
      }
    }
    for (let i = 0; i < this.nearby.length; i++) {
      const item = this.nearby[i];
      const preview = item && previews?.get(item.region.id);
      if (!preview) continue;
      item.detail = true;
      const points = item.level === 2 ? preview.places : preview.districts;
      for (let i = 0; i < points.length; i++) {
        const point = points[i];
        const dx = item.x + point.x * item.radius * 4 - x;
        const dy = item.y + point.y * item.radius * 4 - y;
        const distance = dx * dx + dy * dy;
        if (Math.abs(dx) <= hw && Math.abs(dy) <= hh && distance <= limit) near.keep(point, distance);
      }
    }
    main.sort();
    near.sort();
    const items = this.items;
    for (let i = 0; i < main.count; i++) items[i] = main.items[i];
    for (let i = 0; i < near.count; i++) items[main.count + i] = near.items[i];
    this.count = main.count + near.count;
    items.fill(null, this.count, previousCount);
  }
}
