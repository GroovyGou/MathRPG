export const FORMAT = "mathrpg-aphorism-spec/1";
export const KINDS = ["relation", "translations"];
export const CONTEXTS = ["worlds", "whole"];
export const STATISTICS = ["spearman", "share", "mean"];
export const TIES = ["small", "large"];
export const AXIOM_BITS = { choice: 1, propext: 2, quot: 4, other: 8 };
export const AXIOM_ALIASES = { "Classical.choice": "choice", choice: "choice", propext: "propext", "Quot.sound": "quot", quot: "quot" };
export const TRANSLATION_PLACES_CAP = 400;
export const MEASURES = {
  rank: "the place's rank in the whole model: the longest chain of places below it",
  rank_in_view: "the longest chain below the place inside the view (the context cut at the frame's depth)",
  closure: "how many places of the view the place stands on, directly or not",
  uses: "how many places the place uses directly",
  used_by: "how many places of the view use the place directly",
  distance: "steps from the context's top down to the place, inside the view",
  on_chain: "1 if the place is on the longest chain from the top chosen by the frame's tie-break, else 0",
  near_chain: "1 if the place is on that chain or uses or is used by a place on it directly, else 0",
  choice: "1 if the place rests on Classical.choice, directly or not, else 0",
  propext: "1 if the place rests on propext, directly or not, else 0",
  quot: "1 if the place rests on Quot.sound, directly or not, else 0",
  other: "1 if the place rests on any other axiom (sorryAx included), directly or not, else 0",
  "folder:<prefix>": "1 if the place's folder (its module in Mathlib) starts with <prefix>, else 0",
  "name:<text>": "1 if the place's name contains <text>, else 0",
  logic_n: "the level n of the place's statement as written (Πn or Σn; 0 without a quantifier); none for data",
  sigma: "1 if the statement's outermost quantifier block is existential (Σn), else 0; none for data",
  hidden: "how many leaves of the statement are defined predicates that could hide quantifiers; none for data",
  higher: "1 if a quantifier of the statement ranges over functions or sets, else 0; none for data",
};
export const LOGIC_MEASURES = new Set(["logic_n", "sigma", "hidden", "higher"]);
export const TIE_MEASURES = new Set(["on_chain", "near_chain"]);
export const VIEW_MEASURES = new Set(["rank_in_view", "closure", "used_by", "distance"]);
const LOGIC_LABEL = /^(?:0|[ΠΣ][1-9][0-9]*)$/u;
const RELATION_KEYS = new Set(["text", "kind", "model", "contexts", "worlds", "statistic", "x", "y", "at_least", "among",
  "versus", "verdict", "confidence", "threshold", "frames", "note"]);
const TRANSLATION_KEYS = new Set(["text", "kind", "model", "contexts", "worlds", "measures", "frames", "note"]);
const FRAME_KEYS = new Set(["cut", "tie"]);

export class SpecError extends Error {}

const isInt = v => typeof v === "number" && Number.isInteger(v);
const isNum = v => typeof v === "number" && Number.isFinite(v);
const repr = v => typeof v === "string" ? `'${v}'` : JSON.stringify(v);

export function codepointCompare(a, b) {
  if (a === b) return 0;
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    const x = a.charCodeAt(i), y = b.charCodeAt(i);
    if (x !== y) {
      const xs = x >= 0xd800 && x <= 0xdfff, ys = y >= 0xd800 && y <= 0xdfff;
      if (xs === ys) return x < y ? -1 : 1;
      return xs ? 1 : -1;
    }
  }
  return a.length < b.length ? -1 : 1;
}

export function pyRound(x, digits) {
  if (!Number.isFinite(x) || x === 0) return x;
  const view = new DataView(new ArrayBuffer(8));
  view.setFloat64(0, x);
  const hi = view.getUint32(0), lo = view.getUint32(4);
  const sign = hi >>> 31 ? -1n : 1n;
  const expBits = (hi >>> 20) & 0x7ff;
  let mant = (BigInt(hi & 0xfffff) << 32n) | BigInt(lo);
  let exp;
  if (expBits === 0) exp = -1074;
  else { mant |= 1n << 52n; exp = expBits - 1075; }
  const scale = 10n ** BigInt(digits);
  let q;
  if (exp >= 0) q = mant * (1n << BigInt(exp)) * scale;
  else {
    const den = 1n << BigInt(-exp);
    const num = mant * scale;
    q = num / den;
    const r2 = (num % den) * 2n;
    if (r2 > den || (r2 === den && q % 2n === 1n)) q += 1n;
  }
  const s = (sign * q).toString();
  return Number(`${s}e-${digits}`);
}

export function normalInvCdf(p, mu = 0, sigma = 1) {
  const q = p - 0.5;
  let num, den, r, x;
  if (Math.abs(q) <= 0.425) {
    r = 0.180625 - q * q;
    num = (((((((2.5090809287301226727e+3 * r + 3.3430575583588128105e+4) * r + 6.7265770927008700853e+4) * r +
      4.5921953931549871457e+4) * r + 1.3731693765509461125e+4) * r + 1.9715909503065514427e+3) * r +
      1.3314166789178437745e+2) * r + 3.3871328727963666080e+0) * q;
    den = (((((((5.2264952788528545610e+3 * r + 2.8729085735721942674e+4) * r + 3.9307895800092710610e+4) * r +
      2.1213794301586595867e+4) * r + 5.3941960214247511077e+3) * r + 6.8718700749205790830e+2) * r +
      4.2313330701600911252e+1) * r + 1.0);
    x = num / den;
    return mu + x * sigma;
  }
  r = q <= 0.0 ? p : 1.0 - p;
  r = Math.sqrt(-Math.log(r));
  if (r <= 5.0) {
    r = r - 1.6;
    num = (((((((7.74545014278341407640e-4 * r + 2.27238449892691845833e-2) * r + 2.41780725177450611770e-1) * r +
      1.27045825245236838258e+0) * r + 3.64784832476320460504e+0) * r + 5.76949722146069140550e+0) * r +
      4.63033784615654529590e+0) * r + 1.42343711074968357734e+0);
    den = (((((((1.05075007164441684324e-9 * r + 5.47593808499534494600e-4) * r + 1.51986665636164571966e-2) * r +
      1.48103976427480074590e-1) * r + 6.89767334985100004550e-1) * r + 1.67638483018380384940e+0) * r +
      2.05319162663775882187e+0) * r + 1.0);
  } else {
    r = r - 5.0;
    num = (((((((2.01033439929228813265e-7 * r + 2.71155556874348757815e-5) * r + 1.24266094738807843860e-3) * r +
      2.65321895265761230930e-2) * r + 2.96560571828504891230e-1) * r + 1.78482653991729133580e+0) * r +
      5.46378491116411436990e+0) * r + 6.65790464350110377720e+0);
    den = (((((((2.04426310338993978564e-15 * r + 1.42151175831644588870e-7) * r + 1.84631831751005468180e-5) * r +
      7.86869131145613259100e-4) * r + 1.48753612908506148525e-2) * r + 1.36929880922735805310e-1) * r +
      5.99832206555887937690e-1) * r + 1.0);
  }
  x = num / den;
  if (q < 0.0) x = -x;
  return mu + x * sigma;
}

export function averageRanks(values) {
  const order = values.map((_, i) => i).sort((a, b) => (values[a] < values[b] ? -1 : values[a] > values[b] ? 1 : a - b));
  const out = new Array(values.length).fill(0);
  let i = 0;
  while (i < order.length) {
    let j = i;
    while (j + 1 < order.length && values[order[j + 1]] === values[order[i]]) j++;
    const mean = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) out[order[k]] = mean;
    i = j + 1;
  }
  return out;
}

const pySum = xs => { let s = 0; for (const x of xs) s += x; return s; };

export function spearman(xs, ys) {
  if (xs.length < 3) return null;
  const rx = averageRanks(xs), ry = averageRanks(ys);
  const mx = pySum(rx) / rx.length, my = pySum(ry) / ry.length;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < rx.length; i++) sxy += (rx[i] - mx) * (ry[i] - my);
  for (let i = 0; i < rx.length; i++) sxx += (rx[i] - mx) ** 2;
  for (let i = 0; i < ry.length; i++) syy += (ry[i] - my) ** 2;
  if (sxx === 0 || syy === 0) return null;
  return sxy / Math.sqrt(sxx * syy);
}

export function verdicts(value, threshold) {
  if (value === null || value === undefined) return { at: null, minus: null, plus: null };
  return { at: value >= threshold, minus: value >= threshold - 0.1, plus: value >= threshold + 0.1 };
}

export function summarise(perContext, threshold, reference) {
  const out = {};
  for (const key of ["at", "minus", "plus"]) {
    let same = 0, holds = 0, counted = 0;
    for (const values of Object.values(perContext)) {
      const vs = Object.values(values).filter(v => v !== null).map(v => verdicts(v, threshold)[key]);
      const ref = verdicts(values[reference] ?? null, threshold)[key];
      if (!vs.length || ref === null) continue;
      counted++;
      same += vs.every(v => v === vs[0]) ? 1 : 0;
      holds += ref ? 1 : 0;
    }
    out[key] = { contexts: counted, invariance: counted ? pyRound(same / counted, 4) : null,
      universality: counted ? pyRound(holds / counted, 4) : null };
  }
  return out;
}

function* combinations(items, k, start = 0, prefix = []) {
  if (prefix.length === k) { yield prefix; return; }
  for (let i = start; i < items.length; i++) yield* combinations(items, k, i + 1, [...prefix, items[i]]);
}

export function contradiction(translations) {
  const names = Object.keys(translations);
  const cols = Object.values(translations);
  const n = cols[0].length;
  let disagree = 0;
  const major = new Map();
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const signs = cols.map(r => (r[i] > r[j] ? 1 : 0) - (r[i] < r[j] ? 1 : 0));
      const strict = signs.filter(s => s);
      if (strict.includes(1) && strict.includes(-1)) disagree++;
      const s = pySum(signs);
      major.set(i * n + j, (s > 0 ? 1 : 0) - (s < 0 ? 1 : 0));
    }
  }
  const beats = Array.from({ length: n }, () => new Set());
  for (const [key, m] of major) {
    const i = Math.floor(key / n), j = key % n;
    if (m > 0) beats[i].add(j);
    else if (m < 0) beats[j].add(i);
  }
  let cycles = 0;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) for (let k = j + 1; k < n; k++) {
    if ((beats[i].has(j) && beats[j].has(k) && beats[k].has(i)) || (beats[i].has(k) && beats[k].has(j) && beats[j].has(i))) cycles++;
  }
  const pairwise = {};
  for (const [a, b] of combinations(names, 2)) pairwise[`${a}~${b}`] = spearman(translations[a], translations[b]);
  const total = n * (n - 1) / 2;
  return { readings: names, worlds: n, pairs: total, disagreeing_pairs: disagree,
    disagreeing_share: total ? pyRound(disagree / total, 4) : null, majority_3_cycles: cycles,
    triples: n * (n - 1) * (n - 2) / 6, spearman: pairwise };
}

export class Model {
  constructor({ label, names, down, rank, worlds, axbits = null, folders = null, logic = null, kind = "toy" }) {
    this.label = label;
    this.names = names;
    this._down = down;
    this.rank = rank;
    this.worlds = worlds;
    this.axbits = axbits;
    this.folders = folders;
    this.logic = logic;
    this.kind = kind;
    this.notes = [];
    this._id = null;
  }
  get id() {
    if (!this._id) this._id = new Map(this.names.map((n, i) => [n, i]));
    return this._id;
  }
  down(i) { return this._down(i); }
  folderOf(i) { return this.folders ? this.folders(i) : null; }
  logicOf(i) { return this.logic ? this.logic(i) : null; }
}

function logicTuple(level, hidden, higher) {
  if (level === "0") return [0, 0, hidden, higher ? 1 : 0];
  const n = Number(level.slice(1) || 0);
  return [n, level[0] === "Σ" && n > 0 ? 1 : 0, hidden, higher ? 1 : 0];
}

function toyRanks(names, down) {
  const n = names.length;
  const rank = new Array(n).fill(-1);
  const state = new Uint8Array(n);
  for (let start = 0; start < n; start++) {
    if (state[start]) continue;
    const stack = [[start, 0]];
    const path = [start];
    state[start] = 1;
    while (stack.length) {
      const top = stack[stack.length - 1];
      const [v, k] = top;
      if (k < down[v].length) {
        top[1] = k + 1;
        const u = down[v][k];
        if (state[u] === 1) {
          const cycle = [...path.slice(path.indexOf(u)), u];
          throw new SpecError("toy model has a cycle: " + cycle.map(i => names[i]).join(" uses "));
        }
        if (state[u] === 0) {
          state[u] = 1;
          stack.push([u, 0]);
          path.push(u);
        }
      } else {
        rank[v] = down[v].length ? Math.max(...down[v].map(u => rank[u] + 1)) : 0;
        state[v] = 2;
        stack.pop();
        path.pop();
      }
    }
  }
  return rank;
}

const isPlainObject = v => v !== null && typeof v === "object" && !Array.isArray(v);

export function toyModel(data, label) {
  if (!isPlainObject(data)) throw new SpecError("a toy model is a table with [places]");
  const unknown = Object.keys(data).filter(k => !["name", "places", "worlds", "note"].includes(k)).sort();
  if (unknown.length) throw new SpecError(`toy model: unknown keys ${repr(unknown)} (allowed: name, places, worlds, note)`);
  const places = data.places;
  if (!isPlainObject(places) || !Object.keys(places).length) throw new SpecError("toy model: [places] is missing or empty");
  const names = Object.keys(places);
  const entries = [];
  for (const name of names) {
    let entry = places[name];
    if (Array.isArray(entry)) entry = { uses: entry };
    if (!isPlainObject(entry)) throw new SpecError(`toy model: place '${name}' must be a list of the places it uses or a table`);
    const bad = Object.keys(entry).filter(k => !["uses", "axioms", "folder", "logic", "hidden", "higher"].includes(k)).sort();
    if (bad.length) throw new SpecError(`toy model: place '${name}' has unknown keys ${repr(bad)} (allowed: uses, axioms, folder, logic, hidden, higher)`);
    const uses = entry.uses ?? [];
    if (!Array.isArray(uses) || !uses.every(u => typeof u === "string")) throw new SpecError(`toy model: 'uses' of '${name}' must be a list of names`);
    const axioms = entry.axioms ?? [];
    if (!Array.isArray(axioms) || !axioms.every(a => typeof a === "string")) throw new SpecError(`toy model: 'axioms' of '${name}' must be a list of names`);
    const folder = entry.folder ?? null;
    if (folder !== null && typeof folder !== "string") throw new SpecError(`toy model: 'folder' of '${name}' must be text`);
    const level = entry.logic ?? null;
    if (level !== null && (typeof level !== "string" || !LOGIC_LABEL.test(level))) throw new SpecError(`toy model: 'logic' of '${name}' must be a level such as Π2, Σ1 or 0`);
    const hidden = entry.hidden ?? 0;
    if (!isInt(hidden) || hidden < 0) throw new SpecError(`toy model: 'hidden' of '${name}' must be a whole number`);
    const higher = entry.higher ?? false;
    if (typeof higher !== "boolean") throw new SpecError(`toy model: 'higher' of '${name}' must be true or false`);
    if (level === null && ("hidden" in entry || "higher" in entry)) throw new SpecError(`toy model: '${name}' has 'hidden' or 'higher' but no 'logic' level`);
    entries.push({ uses, axioms, folder, logic: level === null ? null : logicTuple(level, hidden, higher) });
  }
  const index = new Map(names.map((n, i) => [n, i]));
  const implicit = [];
  for (const entry of [...entries]) {
    for (const u of entry.uses) {
      if (!index.has(u)) {
        index.set(u, names.length);
        names.push(u);
        entries.push({ uses: [], axioms: [], folder: null, logic: null });
        implicit.push(u);
      }
    }
  }
  const n = names.length;
  const down = entries.map((e, i) => [...new Set(e.uses.map(u => index.get(u)).filter(j => j !== i))].sort((a, b) => a - b));
  const rank = toyRanks(names, down);
  const own = new Uint8Array(n);
  entries.forEach((e, i) => { for (const a of e.axioms) own[i] |= AXIOM_BITS[AXIOM_ALIASES[a] ?? "other"]; });
  const axbits = new Uint8Array(n);
  const byRank = [...Array(n).keys()].sort((a, b) => rank[a] - rank[b]);
  for (const v of byRank) {
    let b = own[v];
    for (const u of down[v]) b |= axbits[u];
    axbits[v] = b;
  }
  const folders = entries.map(e => e.folder);
  let worlds;
  const worldsRaw = data.worlds;
  if (worldsRaw === undefined || worldsRaw === null) {
    const used = new Set(down.flat());
    worlds = new Map();
    for (let i = 0; i < n; i++) if (!used.has(i)) worlds.set(names[i], i);
  } else {
    if (!isPlainObject(worldsRaw) || !Object.keys(worldsRaw).length) throw new SpecError("toy model: [worlds] must map world names to top places");
    worlds = new Map();
    for (const [w, top] of Object.entries(worldsRaw)) {
      if (!index.has(top)) throw new SpecError(`toy model: world '${w}' has top '${top}', which is not a place`);
      worlds.set(w, index.get(top));
    }
  }
  const logic = entries.map(e => e.logic);
  const model = new Model({ label, names, down: i => down[i], rank, worlds, axbits, folders: i => folders[i], logic: i => logic[i], kind: "toy" });
  model.toyDown = down;
  if (implicit.length) model.notes.push("places named only in 'uses' (added with no uses of their own): " + implicit.join(", "));
  return model;
}

function measureOk(name) {
  if (typeof name !== "string" || name.includes("<") || name.includes(">")) return false;
  if (name in MEASURES) return true;
  for (const prefix of ["folder:", "name:"]) if (name.startsWith(prefix) && name.length > prefix.length) return true;
  return false;
}

function needMeasure(spec, key, required = true) {
  const value = spec[key];
  if (value === undefined || value === null) {
    if (required) throw new SpecError(`'${key}' is missing: one of the measures (run: aphorism_spec.py measures)`);
    return null;
  }
  if (!measureOk(value)) throw new SpecError(`'${key}' = ${repr(value)} is not a measure (run: aphorism_spec.py measures)`);
  return value;
}

export function validate(spec) {
  if (typeof spec.text !== "string" || !spec.text.trim()) throw new SpecError("'text' is missing: the aphorism in words (it is a label; it is not interpreted)");
  const kind = spec.kind ?? "relation";
  if (!KINDS.includes(kind)) throw new SpecError(`'kind' = ${repr(kind)}: use one of ${KINDS.join(", ")}`);
  const allowed = kind === "relation" ? RELATION_KEYS : TRANSLATION_KEYS;
  const unknown = Object.keys(spec).filter(k => !allowed.has(k)).sort();
  if (unknown.length) throw new SpecError(`unknown keys ${repr(unknown)} for kind '${kind}' (allowed: ${[...allowed].sort().join(", ")})`);
  const contexts = spec.contexts ?? "worlds";
  if (!CONTEXTS.includes(contexts)) throw new SpecError(`'contexts' = ${repr(contexts)}: use one of ${CONTEXTS.join(", ")}`);
  const worlds = spec.worlds ?? null;
  if (worlds !== null && (!Array.isArray(worlds) || !worlds.every(w => typeof w === "string"))) throw new SpecError("'worlds' must be a list of world names");
  const frames = spec.frames ?? {};
  if (!isPlainObject(frames) || Object.keys(frames).some(k => !FRAME_KEYS.has(k))) throw new SpecError("[frames] takes only 'cut' and 'tie'");
  const cuts = frames.cut ?? ["all"];
  if (!Array.isArray(cuts) || !cuts.length) throw new SpecError("frames.cut must be a non-empty list of \"all\" and depths (whole numbers >= 1)");
  for (const c of cuts) if (!(c === "all" || (isInt(c) && c >= 1))) throw new SpecError(`frames.cut: ${repr(c)} is neither "all" nor a depth >= 1`);
  if (contexts === "whole" && !(cuts.length === 1 && cuts[0] === "all")) throw new SpecError("contexts = \"whole\" has no cut: leave frames.cut out or set it to [\"all\"]");
  const ties = frames.tie ?? ["small"];
  if (!Array.isArray(ties) || !ties.length || ties.some(t => !TIES.includes(t))) throw new SpecError(`frames.tie must be a non-empty list of ${TIES.join(", ")}`);
  const verdict = spec.verdict ?? "point";
  if (!["point", "interval"].includes(verdict)) throw new SpecError(`'verdict' = ${repr(verdict)}: use "point" or "interval"`);
  const confidence = spec.confidence ?? 0.95;
  if (!isNum(confidence) || !(confidence >= 0.5 && confidence < 1)) throw new SpecError("'confidence' must be a number from 0.5 to below 1 (default 0.95)");
  if (kind === "translations" && ("verdict" in spec || "confidence" in spec)) throw new SpecError("'verdict' and 'confidence' are for kind \"relation\"");
  const out = { text: spec.text, kind, verdict, confidence, contexts, worlds, cuts: cuts.map(c => (c === "all" ? null : c)), ties };
  let used;
  if (kind === "relation") {
    const statistic = spec.statistic;
    if (!STATISTICS.includes(statistic)) throw new SpecError(`'statistic' = ${repr(statistic ?? null)}: use one of ${STATISTICS.join(", ")}`);
    out.statistic = statistic;
    out.x = needMeasure(spec, "x");
    out.y = needMeasure(spec, "y", statistic === "spearman");
    if (statistic !== "spearman" && out.y !== null) throw new SpecError(`'y' is used only by spearman, not by ${statistic}`);
    const atLeast = spec.at_least ?? 1;
    if (statistic !== "share" && "at_least" in spec) throw new SpecError("'at_least' is used only by share");
    if (!isNum(atLeast)) throw new SpecError("'at_least' must be a number");
    out.at_least = atLeast;
    out.among = needMeasure(spec, "among", false);
    out.versus = needMeasure(spec, "versus", false);
    if (out.versus !== null && statistic === "spearman") throw new SpecError("'versus' works with share and mean (a difference of two groups), not with spearman");
    const threshold = spec.threshold;
    if (!isNum(threshold)) throw new SpecError("'threshold' is missing: the verdict holds when the statistic is at least this number");
    out.threshold = threshold;
    used = [out.x, out.y, out.among, out.versus].filter(Boolean);
  } else {
    const measures = spec.measures;
    if (!Array.isArray(measures) || measures.length < 2) throw new SpecError("'measures' must list at least two measures (the translations to compare)");
    for (const m of measures) if (!measureOk(m)) throw new SpecError(`'measures': ${repr(m)} is not a measure (run: aphorism_spec.py measures)`);
    out.measures = measures;
    used = [...measures];
  }
  out.used = used;
  return out;
}

export function viewOf(model, top, cut, whole) {
  const dist = new Map();
  if (whole) {
    for (let i = 0; i < model.names.length; i++) dist.set(i, null);
    dist.set(top, 0);
    const queue = [top];
    for (let h = 0; h < queue.length; h++) {
      const v = queue[h];
      for (const u of model.down(v)) {
        if (dist.get(u) === null && u !== top) {
          dist.set(u, dist.get(v) + 1);
          queue.push(u);
        }
      }
    }
    return dist;
  }
  dist.set(top, 0);
  const queue = [top];
  for (let h = 0; h < queue.length; h++) {
    const v = queue[h];
    if (cut !== null && dist.get(v) === cut) continue;
    for (const u of model.down(v)) {
      if (!dist.has(u)) {
        dist.set(u, dist.get(v) + 1);
        queue.push(u);
      }
    }
  }
  return dist;
}

export function longestChain(model, top, tie) {
  const chain = [top];
  let v = top;
  while (model.rank[v] > 0) {
    const options = [...new Set(model.down(v))].filter(u => model.rank[u] === model.rank[v] - 1)
      .sort((a, b) => codepointCompare(model.names[a], model.names[b]));
    if (!options.length) break;
    v = tie === "small" ? options[0] : options[options.length - 1];
    chain.push(v);
  }
  return chain;
}

export function wholeTop(model, tie) {
  let best = -Infinity;
  for (const r of model.rank) if (r > best) best = r;
  const options = [];
  for (let i = 0; i < model.rank.length; i++) if (model.rank[i] === best) options.push(i);
  options.sort((a, b) => codepointCompare(model.names[a], model.names[b]));
  return tie === "small" ? options[0] : options[options.length - 1];
}

function popcount32(x) {
  x -= (x >>> 1) & 0x55555555;
  x = (x & 0x33333333) + ((x >>> 2) & 0x33333333);
  return (((x + (x >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
}

const ORDERS = new WeakMap();
const CLOSURES = new WeakMap();

function sortedPlaces(model) {
  let entry = ORDERS.get(model);
  if (entry) return entry;
  const n = model.names.length;
  const idx = Array.from({ length: n }, (_, i) => i);
  idx.sort((a, b) => (model.rank[a] - model.rank[b]) || codepointCompare(model.names[a], model.names[b]));
  const order = new Int32Array(n);
  idx.forEach((i, k) => { order[i] = k; });
  entry = { idx, order };
  ORDERS.set(model, entry);
  return entry;
}

export const placeOrder = model => sortedPlaces(model).order;

function closureCounts(model, places, inside) {
  const n = places.length, out = new Map();
  const pos = new Map(places.map((v, k) => [v, k]));
  const parents = new Int32Array(n);
  const kids = places.map(v => {
    const rv = model.rank[v];
    const ks = [];
    for (const u of model.down(v)) if (inside(u) && model.rank[u] < rv) ks.push(pos.get(u));
    return ks;
  });
  for (const ks of kids) for (const k of ks) parents[k]++;
  const bits = new Array(n).fill(null);
  for (let k = 0; k < n; k++) {
    const words = new Uint32Array(((k + 31) >>> 5) || 1);
    for (const c of kids[k]) {
      const b = bits[c];
      for (let w = 0; w < b.length; w++) words[w] |= b[w];
      words[c >>> 5] |= 1 << (c & 31);
      if (--parents[c] === 0) bits[c] = null;
    }
    let count = 0;
    for (let w = 0; w < words.length; w++) count += popcount32(words[w]);
    out.set(places[k], count);
    if (parents[k] > 0) bits[k] = words;
  }
  return out;
}

function wholeClosure(model) {
  let out = CLOSURES.get(model);
  if (!out) {
    out = closureCounts(model, sortedPlaces(model).idx, () => true);
    CLOSURES.set(model, out);
  }
  return out;
}

export class View {
  constructor(model, top, dist, closed = false) {
    this.model = model;
    this.top = top;
    this.dist = dist;
    this.closed = closed;
    const order = placeOrder(model);
    this.places = Int32Array.from(dist.keys()).sort((a, b) => order[a] - order[b]);
    this.places = Array.from(this.places);
    this.inside = new Set(this.places);
    this.cache = new Map();
  }

  measure(name, chain) {
    const key = TIE_MEASURES.has(name) ? `${name}@${(chain ?? []).join(",")}` : name;
    if (!this.cache.has(key)) this.cache.set(key, this.compute(name, chain));
    return this.cache.get(key);
  }

  compute(name, chain) {
    const m = this.model, places = this.places, out = new Map();
    if (name === "rank") { for (const i of places) out.set(i, m.rank[i]); return out; }
    if (name === "uses") { for (const i of places) out.set(i, new Set(m.down(i)).size); return out; }
    if (name === "distance") { for (const i of places) out.set(i, this.dist.get(i)); return out; }
    if (name === "used_by") {
      for (const i of places) out.set(i, 0);
      for (const v of places) for (const u of new Set(m.down(v))) if (this.inside.has(u)) out.set(u, out.get(u) + 1);
      return out;
    }
    if (name === "rank_in_view") {
      for (const v of places) {
        const rv = m.rank[v];
        let best = 0;
        for (const u of m.down(v)) if (this.inside.has(u) && m.rank[u] < rv) best = Math.max(best, out.get(u) + 1);
        out.set(v, best);
      }
      return out;
    }
    if (name === "closure") return this.closure();
    if (name === "on_chain" || name === "near_chain") {
      let on = new Set(chain ?? []);
      if (name === "near_chain") {
        const near = new Set(on);
        for (const v of on) for (const u of m.down(v)) near.add(u);
        for (const v of places) if (m.down(v).some(u => on.has(u))) near.add(v);
        on = near;
      }
      for (const i of places) out.set(i, on.has(i) ? 1 : 0);
      return out;
    }
    if (name in AXIOM_BITS) {
      if (!m.axbits) throw new SpecError("axiom measures on Mathlib need rank/mathlib-axioms.tsv.gz");
      const bit = AXIOM_BITS[name];
      for (const i of places) out.set(i, m.axbits[i] === 255 ? null : (m.axbits[i] & bit ? 1 : 0));
      return out;
    }
    if (name.startsWith("folder:")) {
      const prefix = name.slice("folder:".length);
      for (const i of places) {
        const f = m.folderOf(i);
        out.set(i, f === null && m.kind === "mathlib" ? null : ((f ?? "").startsWith(prefix) ? 1 : 0));
      }
      return out;
    }
    if (LOGIC_MEASURES.has(name)) {
      if (!m.logic) throw new SpecError(`measure '${name}': this model has no logic levels (toy places take a logic level such as Π2)`);
      const k = ["logic_n", "sigma", "hidden", "higher"].indexOf(name);
      for (const i of places) { const f = m.logicOf(i); out.set(i, f === null ? null : f[k]); }
      return out;
    }
    if (name.startsWith("name:")) {
      const text = name.slice("name:".length);
      for (const i of places) out.set(i, m.names[i].includes(text) ? 1 : 0);
      return out;
    }
    throw new SpecError(`unknown measure '${name}'`);
  }

  closure() {
    if (this.closed) {
      const all = wholeClosure(this.model), out = new Map();
      for (const i of this.places) out.set(i, all.get(i));
      return out;
    }
    return closureCounts(this.model, this.places, u => this.inside.has(u));
  }
}

function group(view, among, chain) {
  if (among === null) return view.places;
  const flag = view.measure(among, chain);
  return view.places.filter(i => flag.get(i) !== null && flag.get(i) >= 1);
}

function oneStatistic(view, s, members, chain) {
  const xs = view.measure(s.x, chain);
  if (s.statistic === "spearman") {
    const ys = view.measure(s.y, chain);
    const a = [], b = [];
    for (const i of members) if (xs.get(i) !== null && ys.get(i) !== null) { a.push(xs.get(i)); b.push(ys.get(i)); }
    const rho = spearman(a, b);
    return rho === null ? null : [rho, null, a.length];
  }
  const values = members.map(i => xs.get(i)).filter(v => v !== null);
  if (!values.length) return null;
  const n = values.length;
  if (s.statistic === "share") {
    let c = 0;
    for (const v of values) if (v >= s.at_least) c++;
    const p = c / n;
    return [p, p * (1 - p), n];
  }
  const mean = pySum(values) / n;
  let ss = 0;
  for (const v of values) ss += (v - mean) ** 2;
  return [mean, n > 1 ? ss / (n - 1) : 0, n];
}

const T975 = { 1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
  11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
  21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
  40: 2.021, 60: 2.000, 120: 1.980 };

function tQuantile(df, confidence) {
  const z = normalInvCdf(0.5 + confidence / 2);
  if (Math.abs(confidence - 0.95) > 1e-12 || df > 120) return z;
  for (const k of Object.keys(T975).map(Number).sort((a, b) => a - b)) if (df <= k) return T975[k];
  return z;
}

function wilson(p, n, z) {
  const c = (p + z * z / (2 * n)) / (1 + z * z / n);
  const h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n);
  return [c - h, c + h];
}

function interval(s, one, other) {
  const z = normalInvCdf(0.5 + s.confidence / 2);
  const [value, variance, n] = one;
  if (other === null) {
    if (s.statistic === "spearman") {
      if (n < 4 || Math.abs(value) >= 1) return null;
      const se = Math.sqrt((1 + value * value / 2) / (n - 3));
      return [Math.tanh(Math.atanh(value) - z * se), Math.tanh(Math.atanh(value) + z * se)];
    }
    if (s.statistic === "share") return wilson(value, n, z);
    if (n < 2) return null;
    const h = tQuantile(n - 1, s.confidence) * Math.sqrt(variance / n);
    return [value - h, value + h];
  }
  const [value2, var2, n2] = other;
  const se = Math.sqrt(variance / n + var2 / n2);
  const d = value - value2;
  return [d - z * se, d + z * se];
}

function relationValue(view, s, chain) {
  const one = oneStatistic(view, s, group(view, s.among, chain), chain);
  if (one === null) return null;
  if (s.versus === null) return [one[0], s.verdict === "interval" ? interval(s, one, null) : null];
  const other = oneStatistic(view, s, group(view, s.versus, chain), chain);
  if (other === null) return null;
  return [one[0] - other[0], s.verdict === "interval" ? interval(s, one, other) : null];
}

export function intervalState(ci, threshold) {
  if (ci === null) return "undecided";
  if (ci[0] > threshold) return "holds";
  if (ci[1] < threshold) return "fails";
  return "undecided";
}

function summariseInterval(perContext, threshold, reference) {
  const out = {};
  for (const [key, shift] of [["at", 0.0], ["minus", -0.1], ["plus", 0.1]]) {
    const t = threshold + shift;
    let decidedSame = 0, undecidedRef = 0, holds = 0, fails = 0, counted = 0;
    for (const frames of Object.values(perContext)) {
      const states = Object.values(frames).filter(v => v !== null).map(v => intervalState(v.ci, t));
      const ref = frames[reference] ?? null;
      if (!states.length || ref === null) continue;
      counted++;
      const r = intervalState(ref.ci, t);
      holds += r === "holds" ? 1 : 0;
      fails += r === "fails" ? 1 : 0;
      undecidedRef += r === "undecided" ? 1 : 0;
      decidedSame += states[0] !== "undecided" && states.every(x => x === states[0]) ? 1 : 0;
    }
    const f = v => (counted ? pyRound(v / counted, 4) : null);
    out[key] = { contexts: counted, invariance: f(decidedSame), holds: f(holds), fails: f(fails), undecided: f(undecidedRef) };
  }
  return out;
}

export const frameName = (cut, tie) => `cut ${cut === null ? "all" : cut}, tie ${tie}`;

export function contextsOf(model, s) {
  if (s.contexts === "whole") return ["whole model"];
  let names = [...model.worlds.keys()];
  if (s.worlds !== null) {
    const missing = s.worlds.filter(w => !model.worlds.has(w));
    if (missing.length) throw new SpecError(`worlds not in model '${model.label}': ${missing.slice(0, 10).join(", ")}`);
    names = [...s.worlds];
  }
  if (!names.length) throw new SpecError(`model '${model.label}' has no worlds`);
  return names;
}

function median(xs) {
  const s = [...xs].sort((a, b) => a - b);
  const n = s.length, h = Math.floor(n / 2);
  return n % 2 ? s[h] : (s[h - 1] + s[h]) / 2;
}

export function run(spec, model, { log = () => {}, now = () => Date.now() } = {}) {
  const t0 = now();
  const s = validate(spec);
  for (const m of s.used) {
    if (m in AXIOM_BITS && !model.axbits) throw new SpecError("axiom measures on Mathlib need rank/mathlib-axioms.tsv.gz");
    if (m.startsWith("folder:") && !model.folders) throw new SpecError("folder measures on Mathlib need rank/mathlib-modules.tsv or a .xz of it");
  }
  const contexts = contextsOf(model, s);
  const whole = s.contexts === "whole";
  if (whole && model.kind === "mathlib") throw new SpecError("contexts = \"whole\" is for toy models; Mathlib is too large for one view: use \"worlds\"");
  const frames = [];
  for (const c of s.cuts) for (const t of s.ties) frames.push([c, t]);
  const reference = frameName(...frames[0]);
  const result = { format: FORMAT, spec, model: { label: model.label, places: model.names.length }, notes: [...model.notes],
    contexts: contexts.length, frames: frames.map(f => frameName(...f)), reference_frame: reference };
  const tieUsed = s.used.some(m => TIE_MEASURES.has(m));
  if (s.kind === "relation") {
    const perContext = {}, perContextCi = {};
    contexts.forEach((ctx, k) => {
      perContext[ctx] = {};
      perContextCi[ctx] = {};
      for (const cut of s.cuts) {
        let view = null;
        for (const tie of s.ties) {
          const top = whole ? wholeTop(model, tie) : model.worlds.get(ctx);
          if (view === null || view.top !== top) view = new View(model, top, viewOf(model, top, cut, whole), cut === null);
          const chain = tieUsed ? longestChain(model, top, tie) : null;
          const v = relationValue(view, s, chain);
          const name = frameName(cut, tie);
          perContext[ctx][name] = v === null ? null : pyRound(v[0], 6);
          perContextCi[ctx][name] = v === null ? null : { value: pyRound(v[0], 6), ci: v[1] === null ? null : [pyRound(v[1][0], 6), pyRound(v[1][1], 6)] };
        }
      }
      log({ done: k + 1, of: contexts.length });
    });
    const refs = Object.values(perContext).map(v => v[reference]).filter(v => v !== null && v !== undefined);
    result.threshold = s.threshold;
    result.summary = summarise(perContext, s.threshold, reference);
    if (s.verdict === "interval") {
      result.verdict = { kind: "interval", confidence: s.confidence };
      result.summary_interval = summariseInterval(perContextCi, s.threshold, reference);
      result.per_context_ci = perContextCi;
    }
    result.reference_values = refs.length ? { n: refs.length, min: Math.min(...refs), median: median(refs), max: Math.max(...refs) } : { n: 0 };
    result.per_context = perContext;
  } else {
    const [cut, tie] = frames[0];
    let columns, labels;
    if (whole) {
      const top = wholeTop(model, tie);
      const view = new View(model, top, viewOf(model, top, cut, true), cut === null);
      const units = view.places;
      if (units.length > TRANSLATION_PLACES_CAP) throw new SpecError(`translations over the places of the whole model need at most ${TRANSLATION_PLACES_CAP} places (this model has ${units.length}): use contexts = "worlds"`);
      const chain = longestChain(model, top, tie);
      columns = Object.fromEntries(s.measures.map(m => [m, units.map(i => view.measure(m, chain).get(i))]));
      labels = units.map(i => model.names[i]);
    } else {
      columns = Object.fromEntries(s.measures.map(m => [m, []]));
      labels = [];
      contexts.forEach((ctx, k) => {
        const top = model.worlds.get(ctx);
        const view = new View(model, top, viewOf(model, top, cut, false), cut === null);
        const chain = longestChain(model, top, tie);
        for (const m of s.measures) columns[m].push(view.measure(m, chain).get(top));
        labels.push(ctx);
        log({ done: k + 1, of: contexts.length });
      });
    }
    const keep = labels.map((_, k) => k).filter(k => s.measures.every(m => columns[m][k] !== null && columns[m][k] !== undefined));
    columns = Object.fromEntries(s.measures.map(m => [m, keep.map(k => Number(columns[m][k]))]));
    if (keep.length < 3) throw new SpecError(`translations need at least 3 units with every measure defined (found ${keep.length})`);
    result.units = whole ? "places of the whole model" : "the tops of the worlds";
    result.translations = contradiction(columns);
    result.values = Object.fromEntries(keep.map((k, j) => [labels[k], Object.fromEntries(s.measures.map(m => [m, columns[m][j]]))]));
  }
  result.seconds = pyRound((now() - t0) / 1000, 3);
  return result;
}
