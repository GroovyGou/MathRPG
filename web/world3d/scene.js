import { bounds } from "./camera.js";

export const referenceScenes = {
  ivt: new URL("../../topology/ivt-world-3d.html", import.meta.url),
  reciprocity: new URL("../../topology/reciprocity-world-3d.html", import.meta.url),
};

export async function read(url, asJSON) {
  const response = await fetch(url);
  if (!response.ok) throw Object.assign(new Error(`${response.status}: ${url}`), { status: response.status });
  return asJSON ? response.json() : response.text();
}

// A world page (worlds/<id>-world-3d.html) is generated; a copy built without it answers 404. Say so in words.
export const missingWorldText = "This world's page is not built in this copy. The other worlds still open: go back " +
  "to the atlas (M). To build it, see “This world's page is not built in this copy” in docs/troubleshooting.md.";

export function missingWorld(error) {
  return error?.status === 404 ? Object.assign(new Error(missingWorldText), { status: 404, missingWorld: true }) : error;
}

export async function loadScene(source, embedded, atlasSource) {
  let data = embedded;
  if (source || !data) {
    const reference = atlasSource || (Object.hasOwn(referenceScenes, source || "ivt") && referenceScenes[source || "ivt"]);
    if (reference) {
      // Read the scene literal only. The reference page's scripts never execute here.
      if (reference.pathname.endsWith(".json")) data = await read(reference, true);
      else {
        const html = await read(reference).catch(error => { throw missingWorld(error); });
        const literal = html.match(/const S = ([^\r\n]+);/);
        if (!literal) throw new Error(`Scene literal missing in ${reference}`);
        data = JSON.parse(literal[1]);
      }
    } else {
      const url = new URL(source, document.baseURI);
      if (url.origin !== location.origin) throw new Error("Choose a scene on this site.");
      data = await read(url, true);
    }
  }
  if (!Array.isArray(data?.nodes) || !data.nodes.length || !Array.isArray(data.edges)) {
    throw new Error("A scene needs nodes and edges.");
  }
  return data;
}

export async function atlasScene(region) {
  if (!region.source) throw new Error("This world has no mapped places.");
  return markStatement(await loadScene(region.id, null, region.source), region.statement);
}

export function markStatement(scene, statement) {
  if (!statement) return scene;
  // MR-0033 fog marks the proof at the summit. Foundation places keep their own proof status.
  return { ...scene, nodes: scene.nodes.map(node => node.name === statement ?
    { ...node, fog: "assumed", statementSummit: true, info: "Statement summit · proof in fog at this Mathlib pin" } :
    node) };
}

export class SceneCache {
  constructor(limit, load) {
    this.limit = limit;
    this.load = load;
    this.ready = new Map();
    this.pending = new Map();
  }

  peek(id) {
    return this.ready.get(id);
  }

  touch(id) {
    const scene = this.peek(id);
    if (scene) {
      this.ready.delete(id);
      this.ready.set(id, scene);
    }
    return scene;
  }

  get(id) {
    const scene = this.touch(id);
    if (scene) return Promise.resolve(scene);
    if (this.pending.has(id)) return this.pending.get(id);
    const request = Promise.resolve().then(() => this.load(id)).then(scene => {
      this.ready.set(id, scene);
      if (this.ready.size > this.limit) this.ready.delete(this.ready.keys().next().value);
      return scene;
    }).finally(() => this.pending.delete(id));
    this.pending.set(id, request);
    return request;
  }
}

export function atlasImpostors(scene) {
  const places = scene.nodes.filter(node => isPlace(node));
  const districts = new Map();
  let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
  for (const node of places) {
    const y = node.z - node.y * 0.45;
    left = Math.min(left, node.x);
    right = Math.max(right, node.x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
    const district = node.group ?? node.name.split(".", 1)[0];
    if (!districts.has(district)) districts.set(district, { x: 0, y: 0, count: 0 });
    const center = districts.get(district);
    center.x += node.x;
    center.y += y;
    center.count++;
  }
  const scale = 1 / Math.max(1, right - left, bottom - top);
  const cx = (left + right) / 2, cy = (top + bottom) / 2;
  const point = (x, y) => ({ x: (x - cx) * scale, y: (y - cy) * scale });
  const labels = scene.style?.labels;
  return {
    districts: labels?.length ? labels.map(node => point(node.x, node.z - node.y * 0.45)) :
      [...districts.values()].map(({ x, y, count }) => point(x / count, y / count)),
    places: places.map(node => point(node.x, node.z - node.y * 0.45)),
  };
}

const CONE_ROADS = new Set([0, 1, 4, 5]);

export function phase(time, road, speed, streak, t = 0) {
  const tail = Math.min(0.5, streak / road.length);
  return (time * speed / road.length + road.seed - t + (1 + tail)) % (1 + tail);
}

export function appearanceKind(node) {
  const kind = node.kind || node.role;
  if (node.kind === "theorem") return "Proposition";
  if (["def", "opaque"].includes(node.kind)) return "Definition";
  if (["definition", "inductive", "structure", "class"].includes(kind)) return "Definition";
  if (["theorem", "top", "chain"].includes(kind) || /^top\d+$/.test(kind)) return "Theorem";
  if (kind === "axiom") return "Axiom";
  if (kind === "bedrock") return "Bedrock";
  if (kind === "conjecture") return "Conjecture";
  if (kind === "lemma") return "Lemma";
  if (kind === "counterexample") return "Counterexample";
  return "Proposition";
}

export function kindOf(node) {
  const kind = appearanceKind(node);
  return kind === "Lemma" || kind === "Proposition" ? "Theorem" : kind;
}

export function roadDirection({ p, q }, { id, down, up }) {
  if (p === id) return "down";
  if (q === id) return "up";
  return down.has(p) || !up.has(q) ? "down" : "up";
}

export function isConditional(node) {
  return Number.isInteger(node.conditional) && node.conditional > 0;
}

export function fogDensity(node) {
  if (node.fog === "assumed") return 3;
  if (isConditional(node) && (node.fogDistance === 1 || node.fogDistance === 2)) return 3 - node.fogDistance;
  return 0;
}

export function conditionalText(node) {
  return isConditional(node) ? `stands on ${node.conditional} unproved places` : "";
}

export const LAYOUT_DURATION = 400;
export const LAYOUT_NAMES = new Map([
  ["classic", "classic"], ["metric", "shared foundations"], ["aligned", "aligned to compass"],
  ["compass", "composition compass"], ["residual", "beyond rank"], ["polar", "dominant area"],
]);
const COMPASS_LAYOUTS = new Set(["aligned", "compass", "polar"]);
const isPlace = node => !node.gateway && !["bedrock", "axiom", "anchor"].includes(node.role);
const hasMetricPosition = node => Number.isFinite(node.mx) && Number.isFinite(node.mz);

export function layoutFor(world, requested) {
  return world.layouts.has(requested) ? requested : world.layouts.has("metric") ? "metric" : "classic";
}

export function colourFor(world, requested) {
  return world.composition && ["size", "area"].includes(requested) ? requested : "district";
}

export function colourURL(href, mode) {
  const url = new URL(href);
  url.searchParams.set("colour", mode);
  return url;
}

export function areaName(area) {
  return area.replace(/^Mathlib\./, "");
}

// Integration fix (MR-0046): a mixed fraction such as "18 412/491 %" is exact but unreadable. Show the percentage to
// one decimal and the exact counts beside it, so nothing is lost: "18.8 % (185 / 982)".
function exactPercent(count, total) {
  return `${(100 * count / total).toFixed(1)} % (${count} / ${total})`;
}

export class FoundationComposition {
  constructor(data, nodes) {
    this.areas = data.areas;
    this.corners = data.corners;
    const topAreas = data.worldClosure.areas.slice(0, 6).map(([name]) => areaName(name));
    this.worldSummary = topAreas.length ? "This world rests on: " + topAreas.join(", ") : "";
    let min = Infinity, max = 0;
    const present = new Set();
    for (const { composition } of nodes) {
      if (!composition) continue;
      min = Math.min(min, composition[0]);
      max = Math.max(max, composition[0]);
      present.add(composition[1]);
    }
    this.min = min;
    this.max = max;
    this.present = [...present].sort((a, b) => a - b);
  }

  sizeFraction(size) {
    return this.max === this.min ? 0.5 : Math.log(size / this.min) / Math.log(this.max / this.min);
  }

  sizeLabels() {
    const ratio = this.max / this.min;
    return [...new Set([this.min, ...[0.25, 0.5, 0.75].map(t => Math.round(this.min * ratio ** t)), this.max])];
  }

  profile(node) {
    if (!node.composition) return null;
    const [size, , areas, other, overlaps] = node.composition;
    const shares = [...areas, ...(other ? [[-1, other]] : [])].sort((a, b) => b[1] - a[1]);
    return {
      size,
      shares: shares.map(([area, count]) => ({
        area, count, name: area < 0 ? "Other areas" : areaName(this.areas[area][0]), percent: exactPercent(count, size),
      })),
      corners: this.corners.map((name, i) => ({
        name, count: overlaps[i], percent: exactPercent(overlaps[i], size),
      })),
    };
  }
}

export class LayoutTransition {
  constructor(world) {
    this.reset(world);
  }

  reset(world) {
    this.mode = "classic";
    this.progress = 1;
    this.from = this.to = world.layouts.get("classic");
  }

  get classic() {
    return this.mode === "classic" && this.progress === 1;
  }

  switchTo(mode, positions, now, reduced) {
    if (this.mode === mode) return false;
    const { from, to, progress } = this;
    this.from = progress === 1 ? to : Float32Array.from(from, (value, i) => value + (to[i] - value) * progress);
    this.to = positions;
    this.mode = mode;
    this.start = now;
    this.progress = 0;
    this.advance(now, reduced);
    return true;
  }

  advance(now, reduced) {
    if (this.progress === 1) return;
    const t = reduced ? 1 : Math.min(1, Math.max(0, (now - this.start) / LAYOUT_DURATION));
    this.progress = t * t * (3 - 2 * t);
  }

  offset(index) {
    if (index < 0 || this.classic) return 0;
    const end = this.to[index];
    return this.progress === 1 ? end : this.from[index] + (end - this.from[index]) * this.progress;
  }
}

export class World {
  constructor(scene) {
    this.scene = scene;
    this.style = scene.style || {};
    this.nodes = scene.nodes;
    if (scene.composition && this.nodes.some(node => node.composition)) {
      this.composition = new FoundationComposition(scene.composition, this.nodes);
    }
    const labels = this.style.labels || [];
    const entries = this.nodes.concat(labels);
    this.layoutIndices = new Map(entries.map((node, i) => [node, i]));
    const available = new Set(Object.keys(scene.layouts || {}));
    if (entries.some(hasMetricPosition)) available.add("metric");
    const names = [...LAYOUT_NAMES.keys(), ...[...available].filter(name => !LAYOUT_NAMES.has(name)).sort()];
    this.layouts = new Map([["classic", new Float32Array(3 * entries.length)]]);
    this.layoutFallbacks = new Map();
    for (const name of names) {
      if (!available.has(name) || name === "classic") continue;
      const record = scene.layouts?.[name];
      const deltas = new Float32Array(3 * entries.length), missing = [];
      entries.forEach((node, i) => {
        if (node.gateway) return;
        const label = i >= this.nodes.length;
        const j = label ? i - this.nodes.length : i;
        const positions = label ? record?.labels : record?.positions;
        const x = record?.positions ? positions?.[2 * j] : name === "metric" ? node.mx : null;
        const z = record?.positions ? positions?.[2 * j + 1] : name === "metric" ? node.mz : null;
        if (Number.isFinite(x) && Number.isFinite(z)) {
          deltas[3 * i] = x - node.x;
          deltas[3 * i + 2] = z - node.z;
        } else if (i < this.nodes.length && isPlace(node)) missing.push(node.name);
      });
      record?.medoids?.forEach((id, j) => {
        const label = labels[j], medoid = this.nodes[id];
        const x = record.positions[2 * id] ?? medoid.x, z = record.positions[2 * id + 1] ?? medoid.z;
        const setOffset = (i, node) => {
          deltas[3 * i] = x - node.x;
          deltas[3 * i + 1] = medoid.y - node.y;
          deltas[3 * i + 2] = z - node.z;
        };
        setOffset(this.nodes.length + j, label);
        if (label.anchor !== undefined) setOffset(label.anchor, this.nodes[label.anchor]);
      });
      this.layouts.set(name, deltas);
      if (missing.length) this.layoutFallbacks.set(name, missing);
    }
    if (scene.compass?.length) {
      const places = this.nodes.flatMap((node, i) => isPlace(node) ? [i] : []);
      if (places.length) {
        const mean = axis => places.reduce((sum, i) => sum + this.nodes[i][axis], 0) / places.length;
        const x = mean("x"), z = mean("z");
        // Match the layouts' p95 spread so a few outlying places do not push the ring out of view.
        let radius = 1;
        for (const [name, deltas] of this.layouts) {
          if (!COMPASS_LAYOUTS.has(name)) continue;
          const distances = places.map(i =>
            Math.hypot(this.nodes[i].x + deltas[3 * i] - x, this.nodes[i].z + deltas[3 * i + 2] - z));
          distances.sort((a, b) => a - b);
          radius = Math.max(radius, distances[Math.floor(distances.length * 0.95)]);
        }
        radius *= 1.12;
        this.compass = { x, z, radius, labels: scene.compass.map(([area, angle]) => ({
          text: areaName(area), x: x + radius * Math.cos(angle), y: 0, z: z + radius * Math.sin(angle),
          compass: true,
        })) };
      }
    }
    this.grouped = this.style.navigate === "group";
    this.root = { name: this.style.title || scene.root, ids: null };
    this.stack = [this.root];
    this.down = this.nodes.map(() => []);
    this.cones = this.nodes.map(() => []);
    this.up = this.nodes.map(() => []);
    this.incident = this.nodes.map(() => []);
    this.visibleIds = this.nodes.flatMap((node, id) => node.hidden ? [] : [id]);
    this.fogMarks = this.visibleIds.flatMap(id => {
      const node = this.nodes[id], density = fogDensity(node), dashed = isConditional(node);
      return density || dashed ? [{ id, density, dashed }] : [];
    });
    const initial = bounds(this.nodes, this.nodes.map((_, id) => id));
    this.speed = initial.span / 12;
    this.streak = this.speed * 0.35;
    this.roads = scene.edges.map(([p, q, kind], id) => {
      const a = this.nodes[q], b = this.nodes[p];
      const road = { id, p, q, kind, a, b,
        length: Math.max(Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z), initial.span / 60),
        seed: ((p * 7919 + q * 104729) % 1000) / 1000 };
      if (CONE_ROADS.has(kind)) this.cones[p].push(q);
      if (kind !== 2) {
        this.down[p].push(q);
        this.up[q].push(p);
        this.incident[p].push(road);
        if (p !== q) this.incident[q].push(road);
      }
      return road;
    });
    this.updateRealm();
  }

  compassFor(mode) { return COMPASS_LAYOUTS.has(mode) ? this.compass : undefined; }

  layoutIndex(node) { return node.layoutIndex ?? this.layoutIndices.get(node) ?? -1; }

  layoutBounds(layout) {
    if (layout.classic) return this.bounds;
    let loX = Infinity, loY = Infinity, loZ = Infinity, hiX = -Infinity, hiY = -Infinity, hiZ = -Infinity;
    for (const id of this.ids) {
      const n = this.nodes[id], x = n.x + layout.offset(3 * id), z = n.z + layout.offset(3 * id + 2);
      loX = Math.min(loX, x); loY = Math.min(loY, n.y); loZ = Math.min(loZ, z);
      hiX = Math.max(hiX, x); hiY = Math.max(hiY, n.y); hiZ = Math.max(hiZ, z);
    }
    return this.ids.length ? { center: [(loX + hiX) / 2, (loY + hiY) / 2, (loZ + hiZ) / 2],
      span: Math.max(1, Math.hypot(hiX - loX, hiY - loY, hiZ - loZ)) } : this.bounds;
  }

  get realm() { return this.stack.at(-1); }

  visible(id) { return !this.nodes[id].hidden && (!this.realm.ids || this.realm.ids.has(id)); }

  closure(id, adjacency, allows) {
    const seen = new Set([id]), todo = [id];
    while (todo.length) for (const next of adjacency[todo.pop()]) {
      if (!seen.has(next) && allows(next)) {
        seen.add(next);
        todo.push(next);
      }
    }
    return seen;
  }

  enter(id) {
    const n = this.nodes[id], current = this.realm.ids;
    const district = this.grouped && !current && Boolean(n.group);
    const ids = district ? new Set(this.visibleIds.filter(i => {
      const node = this.nodes[i];
      return node.group === n.group || node.over?.includes(n.group);
    })) : this.closure(id, this.cones, i => !current || current.has(i));
    if (ids.size <= 1 || (current && ids.size >= current.size)) return false;
    this.stack.push({ name: district ? n.group : n.name, ids });
    this.updateRealm();
    return true;
  }

  back(level = this.stack.length - 2) {
    if (level < 0 || level >= this.stack.length - 1) return false;
    this.stack.length = level + 1;
    this.updateRealm();
    return true;
  }

  updateRealm() {
    const set = this.realm.ids;
    this.ids = set ? [...set].filter(i => this.visible(i)) : this.visibleIds;
    this.bounds = bounds(this.nodes, this.ids);
    this.realmRoads = set ? this.roads.filter(r => set.has(r.p) && set.has(r.q)) : this.roads;
    this.baseRoads = !set && this.grouped ? this.realmRoads.filter(r => r.kind !== 0) : this.realmRoads;
    this.flowRoads = this.realmRoads.filter(r => r.kind !== 2);
    const labels = this.style.labels, districts = labels?.[0]?.districtSize;
    this.labels = !set && labels ? labels.slice(0, districts ? labels.length : 40) : [];
    if (set || !labels || (districts && !this.grouped)) {
      const candidates = set ? this.ids : this.ids.filter(i => this.nodes[i].role === "top");
      const top = candidates.reduce((best, id) =>
        best === null || this.nodes[id].rank > this.nodes[best].rank ? id : best, null);
      if (top !== null) this.labels.push({ ...this.nodes[top], layoutIndex: top, text: "▲ " + this.nodes[top].name,
        colour: "#FF7333", top: true });
    }
  }

  litRoads(hover, selection) {
    if (selection) return this.flowRoads.filter(r => selection.has(r.p) && selection.has(r.q)).slice(0, 4000);
    if (this.flowRoads.length <= 2500) return this.flowRoads;
    const set = this.realm.ids;
    if (hover >= 0) return (this.incident[hover] || []).filter(r => !set || (set.has(r.p) && set.has(r.q)));
    // A large world animates an even, fixed sample of its roads, so flow is never empty.
    const stride = this.flowRoads.length / 2500;
    return Array.from({ length: 2500 }, (_, i) => this.flowRoads[Math.floor(i * stride)]);
  }

  neighbours(id, direction) {
    return [...new Set(this[direction][id].filter(i => i !== id && this.visible(i)))];
  }

  focus(id, mode, depth = 1) {
    const expand = direction => {
      const seen = new Set([id]), queue = [id];
      for (let step = 0, head = 0; head < queue.length && (!depth || step < depth); step++) {
        const end = queue.length;
        for (; head < end; head++) for (const next of this[direction][queue[head]]) {
          if (!seen.has(next) && this.visible(next)) {
            seen.add(next);
            queue.push(next);
          }
        }
      }
      return seen;
    };
    const down = mode === "impact" ? new Set() : expand("down");
    const up = mode === "needs" ? new Set() : expand("up");
    const ids = new Set([...down, ...up]);
    const roads = [];
    for (const p of ids) for (const road of this.incident[p]) {
      if (road.p === p && ids.has(road.q)) roads.push(road);
    }
    return { id, ids, roads, down, up };
  }

  selection(id, mode) {
    const needs = this.closure(id, this.down, i => this.visible(i));
    const impact = this.closure(id, this.up, i => this.visible(i));
    const reading = [...needs].filter(i => i !== id).sort((a, b) =>
      this.nodes[a].rank - this.nodes[b].rank || (this.nodes[a].name < this.nodes[b].name ? -1 : 1));
    const chain = [id], seen = new Set(chain);
    for (let current = id; chain.length <= 400;) {
      const next = this.down[current].reduce((best, i) =>
        this.visible(i) && (best === undefined || this.nodes[i].rank > this.nodes[best].rank) ? i : best, undefined);
      if (next === undefined || seen.has(next)) break;
      chain.push(next);
      seen.add(next);
      current = next;
    }
    return { id, mode, needs, impact, reading, chain, lit: mode === "needs" ? needs : impact };
  }
}
