import { AXIOM_BITS, LOGIC_MEASURES, SpecError, intervalState, run, toyModel, validate } from "./engine.js";

export const TARGETS = {
  fails: "a model where the claim fails in some world",
  holds: "a model where the claim holds in every world and every frame",
  frame: "a model where the verdict depends on the frame",
  disagree: "a model where the translations disagree on some pair",
  agree: "a model where the translations never disagree",
};

const AXIOM_NAMES = { choice: "Classical.choice", propext: "propext", quot: "Quot.sound", other: "sorryAx" };
const LOGIC_LEVELS = [null, "0", "Π1", "Σ1", "Π2"];

export function features(s) {
  const out = [];
  for (const m of s.used) {
    if (m in AXIOM_BITS && !out.some(f => f.kind === "axiom" && f.measure === m)) out.push({ kind: "axiom", measure: m, values: [false, true] });
    else if (m.startsWith("folder:") && !out.some(f => f.kind === "folder" && f.measure === m)) out.push({ kind: "folder", measure: m, values: [false, true] });
    else if (m.startsWith("name:") && !out.some(f => f.kind === "name" && f.measure === m)) out.push({ kind: "name", measure: m, values: [false, true] });
    else if (LOGIC_MEASURES.has(m) && !out.some(f => f.kind === "logic")) out.push({ kind: "logic", measure: m, values: LOGIC_LEVELS });
  }
  return out;
}

const letters = n => Array.from({ length: n }, (_, i) => (i < 26 ? String.fromCharCode(97 + i) : `p${i}`));

export function buildModel(n, edges, attrs, feats, label = "found model") {
  const names = letters(n);
  const places = {};
  for (let i = n - 1; i >= 0; i--) {
    const entry = { uses: edges.filter(([a]) => a === i).map(([, b]) => names[b]) };
    const axioms = [], folders = [];
    let name = names[i];
    feats.forEach((f, k) => {
      const v = attrs[i][k];
      if (f.kind === "axiom" && v) axioms.push(AXIOM_NAMES[f.measure]);
      if (f.kind === "folder") folders.push(v ? f.measure.slice("folder:".length) : "Other");
      if (f.kind === "name" && v) name = `${name}_${f.measure.slice("name:".length)}`;
      if (f.kind === "logic" && v !== null) entry.logic = v;
    });
    if (axioms.length) entry.axioms = axioms;
    if (folders.length) entry.folder = folders.find(x => x !== "Other") ?? "Other";
    places[name] = entry;
    names[i] = name;
  }
  for (const entry of Object.values(places)) entry.uses = entry.uses.map(u => names[letters(n).indexOf(u)] ?? u);
  return { name: label, places };
}

export function judge(result, s, target) {
  if (s.kind === "translations") {
    const t = result.translations;
    if (target === "disagree") return t.disagreeing_pairs > 0;
    if (target === "agree") return t.pairs > 0 && t.disagreeing_pairs === 0;
    return false;
  }
  const ref = result.reference_frame;
  const interval = s.verdict === "interval";
  const ctxs = Object.keys(result.per_context);
  if (!ctxs.length) return false;
  const state = (ctx, frame) => {
    if (interval) {
      const v = result.per_context_ci[ctx][frame];
      return v === null ? null : intervalState(v.ci, s.threshold);
    }
    const v = result.per_context[ctx][frame];
    return v === null ? null : (v >= s.threshold ? "holds" : "fails");
  };
  if (target === "fails") return ctxs.some(c => state(c, ref) === "fails");
  if (target === "holds") return ctxs.every(c => result.frames.every(f => state(c, f) === "holds"));
  if (target === "frame") return ctxs.some(c => {
    const st = result.frames.map(f => state(c, f)).filter(x => x === "holds" || x === "fails");
    return st.includes("holds") && st.includes("fails");
  });
  return false;
}

function* masksBySize(pairs) {
  const total = 1 << pairs;
  const order = Array.from({ length: total }, (_, m) => m);
  const pop = m => { let c = 0; while (m) { c += m & 1; m >>>= 1; } return c; };
  order.sort((a, b) => pop(a) - pop(b) || a - b);
  yield* order;
}

function* attributeVectors(n, feats) {
  if (!feats.length) { yield Array.from({ length: n }, () => []); return; }
  const per = [];
  const rec = (k, acc) => {
    if (k === feats.length) { per.push(acc); return; }
    for (const v of feats[k].values) rec(k + 1, [...acc, v]);
  };
  rec(0, []);
  const idx = new Array(n).fill(0);
  for (;;) {
    yield idx.map(j => per[j]);
    let i = 0;
    while (i < n && ++idx[i] === per.length) idx[i++] = 0;
    if (i === n) return;
  }
}

export function attributeCount(n, feats) {
  const per = feats.reduce((a, f) => a * f.values.length, 1);
  return per ** n;
}

function mulberry(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function tryModel(spec, s, model, target) {
  const withModel = { ...spec, model: model };
  if (s.contexts === "worlds" && spec.worlds) delete withModel.worlds;
  let built;
  try { built = toyModel(model, model.name); } catch { return null; }
  let result;
  try { result = run(withModel, built); } catch (e) { if (e instanceof SpecError) return null; throw e; }
  return judge(result, s, target) ? result : null;
}

export function* exhaustive(spec, { target = "fails", minPlaces = 2, maxPlaces = 5, budget = 200000 } = {}) {
  const s = validate({ ...spec, model: undefined });
  const feats = features(s);
  let tries = 0;
  const covered = [];
  for (let n = Math.max(1, minPlaces); n <= maxPlaces; n++) {
    const pairs = [];
    for (let i = 1; i < n; i++) for (let j = 0; j < i; j++) pairs.push([i, j]);
    const space = (2 ** pairs.length) * attributeCount(n, feats);
    let done = 0;
    for (const mask of masksBySize(pairs.length)) {
      const edges = pairs.filter((_, k) => mask & (1 << k));
      for (const attrs of attributeVectors(n, feats)) {
        if (tries >= budget) {
          yield { type: "end", found: null, tries, covered, stoppedAt: n };
          return;
        }
        tries++;
        done++;
        const model = buildModel(n, edges, attrs, feats);
        const result = tryModel(spec, s, model, target);
        if (result) {
          yield { type: "end", found: { model, result, places: n, edges: edges.length }, tries, covered };
          return;
        }
        if (tries % 2000 === 0) yield { type: "progress", tries, places: n, done, space };
      }
    }
    covered.push({ places: n, models: space });
  }
  yield { type: "end", found: null, tries, covered };
}

function mutate(model, rnd, feats) {
  const names = Object.keys(model.places);
  const copy = JSON.parse(JSON.stringify(model));
  const pick = xs => xs[Math.floor(rnd() * xs.length)];
  const r = rnd();
  if (r < 0.35 && names.length > 1) {
    const a = pick(names), b = pick(names.filter(x => x !== a));
    const uses = copy.places[a].uses ?? (copy.places[a].uses = []);
    const k = uses.indexOf(b);
    if (k >= 0) uses.splice(k, 1); else uses.push(b);
  } else if (r < 0.55) {
    const name = `n${names.length}_${Math.floor(rnd() * 1e6).toString(36)}`;
    copy.places[name] = { uses: rnd() < 0.5 ? [] : [pick(names)] };
    if (rnd() < 0.5) {
      const host = pick(names);
      (copy.places[host].uses ??= []).push(name);
    }
  } else if (r < 0.7 && names.length > 2) {
    const gone = pick(names);
    delete copy.places[gone];
    for (const p of Object.values(copy.places)) if (p.uses) p.uses = p.uses.filter(u => u !== gone);
    if (copy.worlds) for (const [w, top] of Object.entries(copy.worlds)) if (top === gone) delete copy.worlds[w];
    if (copy.worlds && !Object.keys(copy.worlds).length) delete copy.worlds;
  } else if (feats.length) {
    const f = pick(feats), name = pick(names), p = copy.places[name];
    if (f.kind === "axiom") {
      const ax = AXIOM_NAMES[f.measure];
      p.axioms = (p.axioms ?? []).includes(ax) ? p.axioms.filter(a => a !== ax) : [...(p.axioms ?? []), ax];
    } else if (f.kind === "folder") {
      const prefix = f.measure.slice("folder:".length);
      p.folder = p.folder?.startsWith(prefix) ? "Other" : prefix;
    } else if (f.kind === "logic") {
      p.logic = pick(LOGIC_LEVELS.filter(Boolean));
    } else if (f.kind === "name") {
      const text = f.measure.slice("name:".length);
      const fresh = name.includes(text) ? name.split(text).join("") || `x${names.length}` : `${name}_${text}`;
      if (!(fresh in copy.places)) {
        copy.places[fresh] = p;
        delete copy.places[name];
        for (const q of Object.values(copy.places)) if (q.uses) q.uses = q.uses.map(u => (u === name ? fresh : u));
        if (copy.worlds) for (const [w, top] of Object.entries(copy.worlds)) if (top === name) copy.worlds[w] = fresh;
      }
    }
  }
  for (const p of Object.values(copy.places)) if (Array.isArray(p.uses)) p.uses = [...new Set(p.uses)];
  return copy;
}

const sizeOf = model => [Object.keys(model.places).length, Object.values(model.places).reduce((a, p) => a + (p.uses?.length ?? 0), 0)];

export function* mutations(spec, start, { target = "fails", budget = 20000, seed = 1 } = {}) {
  const s = validate({ ...spec, model: undefined });
  const feats = features(s);
  const rnd = mulberry(seed);
  let best = null;
  let current = JSON.parse(JSON.stringify(start));
  current.name = "found model";
  for (let tries = 1; tries <= budget; tries++) {
    const candidate = mutate(current, rnd, feats);
    const result = tryModel(spec, s, candidate, target);
    if (result) {
      const size = sizeOf(candidate);
      if (!best || size[0] < best.size[0] || (size[0] === best.size[0] && size[1] < best.size[1])) {
        best = { model: candidate, result, size };
        yield { type: "better", tries, places: size[0], edges: size[1] };
      }
      current = candidate;
    } else if (!best || rnd() < 0.3) {
      try { toyModel(candidate, "x"); current = candidate; } catch { }
    } else {
      current = JSON.parse(JSON.stringify(best.model));
    }
    if (tries % 1000 === 0) yield { type: "progress", tries };
  }
  yield { type: "end", found: best && { model: best.model, result: best.result, places: best.size[0], edges: best.size[1] }, tries: budget };
}
