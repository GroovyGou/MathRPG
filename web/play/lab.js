import { el } from "./quest.js";
import { routeHash } from "./routes.js";
import { MEASURES, STATISTICS, toyModel, validate } from "./aphorism/engine.js";
import { PACK_COMMAND } from "./aphorism/pack.js";
import { TARGETS } from "./aphorism/search.js";
import { parse, stringify } from "./aphorism/toml.js";
import { frameCells, frameGridElement } from "./aphorism/frames.js";
import { addPlace, layout, removePlace, toggleUse } from "./aphorism/graph.js";
import { showProofs } from "./aphorism/proofs.js";

const EXAMPLES_DIR = new URL("../../aphorisms/examples/", import.meta.url);
const PACK_META = new URL("../../rank/aphorism-web/meta.json", import.meta.url);
const SVG = "http://www.w3.org/2000/svg";

export const EXAMPLES = Object.freeze([
  ["chain-spine-toy.toml", "The longest chain is the spine (toy)"],
  ["height-rank-toy.toml", "Height on the map is the rank (toy)"],
  ["deeper-translations-toy.toml", "Three translations of deeper (toy)"],
  ["statement-forms-toy.toml", "Deep statements alternate more quantifiers (toy)"],
  ["deeper-translations-mathlib.toml", "Three translations of deeper (Mathlib)"],
  ["choice-analysis-mathlib.toml", "Analysis rests on choice more than algebra (Mathlib)"],
]);

export const STORIES = Object.freeze([
  ["Deeper results stand on more (Mathlib, cones)", { text: "Deeper results stand on more.", model: "mathlib",
    statistic: "spearman", x: "closure", y: "rank_in_view", threshold: 0.5, frames: { cut: ["all", 2, 4, 6] } }],
  ["The longest chain is the spine (Mathlib)", { text: "The longest chain is the spine of the proof.", model: "mathlib",
    statistic: "share", x: "near_chain", threshold: 0.5, frames: { tie: ["small", "large"] } }],
  ["Most foundations rest on choice (Mathlib)", { text: "Most of a world's foundations rest on Classical.choice.",
    model: "mathlib", statistic: "share", x: "choice", threshold: 0.5 }],
]);

export const SEARCH_LIMITS = Object.freeze({ places: [2, 7], budget: 400000, mutationBudget: 50000 });

const MEASURE_NAMES = Object.keys(MEASURES).filter(m => !m.includes("<"));
const list = text => String(text ?? "").split(",").map(s => s.trim()).filter(Boolean);
const percent = v => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);
const fixed = v => (v === null || v === undefined ? "–" : Number(v).toFixed(2));

export function specFromFields(f) {
  const spec = { text: String(f.text ?? "").trim() || "My claim." };
  if (String(f.note ?? "").trim()) spec.note = f.note.trim();
  const translations = f.kind === "translations";
  if (translations) spec.kind = "translations";
  if (f.contexts === "whole") spec.contexts = "whole";
  const worlds = list(f.worlds);
  if (worlds.length) spec.worlds = worlds;
  if (translations) {
    spec.measures = list(f.measures);
  } else {
    spec.statistic = f.statistic;
    spec.x = String(f.x ?? "").trim();
    if (f.statistic === "spearman") spec.y = String(f.y ?? "").trim();
    if (f.statistic === "share" && String(f.at_least ?? "").trim() !== "" && Number(f.at_least) !== 1) spec.at_least = Number(f.at_least);
    if (String(f.among ?? "").trim()) spec.among = f.among.trim();
    if (String(f.versus ?? "").trim() && f.statistic !== "spearman") spec.versus = f.versus.trim();
    if (f.verdict === "interval") {
      spec.verdict = "interval";
      if (String(f.confidence ?? "").trim() !== "" && Number(f.confidence) !== 0.95) spec.confidence = Number(f.confidence);
    }
    spec.threshold = String(f.threshold ?? "").trim() === "" ? undefined : Number(f.threshold);
    if (spec.threshold === undefined) delete spec.threshold;
  }
  const cuts = list(f.cut).map(c => (c === "all" ? "all" : Number(c)));
  const ties = [f.tieSmall && "small", f.tieLarge && "large"].filter(Boolean);
  const frames = {};
  if (cuts.length && !(cuts.length === 1 && cuts[0] === "all")) frames.cut = cuts;
  if (ties.length && !(ties.length === 1 && ties[0] === "small")) frames.tie = ties;
  if (Object.keys(frames).length) spec.frames = frames;
  return spec;
}

export function fieldsFromSpec(spec) {
  const frames = spec.frames ?? {};
  const ties = frames.tie ?? ["small"];
  return {
    text: spec.text ?? "", note: spec.note ?? "", kind: spec.kind ?? "relation", contexts: spec.contexts ?? "worlds",
    worlds: (spec.worlds ?? []).join(", "), measures: (spec.measures ?? []).join(", "),
    statistic: spec.statistic ?? "share", x: spec.x ?? "", y: spec.y ?? "", among: spec.among ?? "", versus: spec.versus ?? "",
    at_least: spec.at_least === undefined ? "" : String(spec.at_least), verdict: spec.verdict ?? "point",
    confidence: spec.confidence === undefined ? "" : String(spec.confidence),
    threshold: spec.threshold === undefined ? "" : String(spec.threshold),
    cut: (frames.cut ?? ["all"]).join(", "), tieSmall: ties.includes("small"), tieLarge: ties.includes("large"),
  };
}

export function withModel(spec, model) {
  const out = {};
  for (const key of ["text", "note", "kind"]) if (key in spec) out[key] = spec[key];
  out.model = model;
  for (const [key, value] of Object.entries(spec)) if (!(key in out) && key !== "model") out[key] = value;
  return out;
}

export function encodeShare(value) {
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function decodeShare(text) {
  const b64 = String(text).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
  return JSON.parse(new TextDecoder().decode(Uint8Array.from(raw, c => c.charCodeAt(0))));
}

export const STATE_LABELS = Object.freeze({
  holds: "Holds", fails: "Fails", frame: "Depends on the frame", mixed: "Holds in some contexts",
  undecided: "Undecided", none: "No value", agree: "The translations agree", disagree: "The translations disagree",
});

export function contextNoun(r) {
  if (r.spec?.contexts === "whole") return "context";
  return r.contexts === 1 ? "world" : "worlds";
}

export function readResult(r) {
  if (r.translations) {
    const t = r.translations;
    return { state: t.disagreeing_pairs ? "disagree" : "agree",
      line: `${t.readings.length} translations over ${t.worlds} ${r.units}: two of them give opposite answers for ` +
        `${percent(t.disagreeing_share)} of the ${t.pairs.toLocaleString("en")} pairs, with ` +
        `${t.majority_3_cycles.toLocaleString("en")} majority cycles.` };
  }
  const noun = contextNoun(r);
  if (r.summary_interval) {
    const s = r.summary_interval.at;
    if (!s.contexts) return { state: "none", line: "No context has a value in the reference frame." };
    const state = s.holds === 1 ? "holds" : s.fails === 1 ? "fails" : s.undecided === 1 ? "undecided" : "mixed";
    return { state, line: `With ${Math.round(r.verdict.confidence * 100)}% intervals, in the reference frame ` +
      `(${r.reference_frame}) it holds in ${percent(s.holds)}, fails in ${percent(s.fails)} and is undecided in ` +
      `${percent(s.undecided)} of the ${s.contexts} ${noun}; decided the same way in every frame in ${percent(s.invariance)}.` };
  }
  const s = r.summary.at;
  if (!s.contexts) return { state: "none", line: "No context has a value in the reference frame." };
  const state = s.invariance < 1 ? "frame" : s.universality === 1 ? "holds" : s.universality === 0 ? "fails" : "mixed";
  const held = Math.round(s.universality * s.contexts);
  const line = s.contexts === 1
    ? `In the reference frame (${r.reference_frame}) it ${held ? "holds" : "fails"}; ` +
      `${s.invariance === 1 ? "every frame tried gives the same verdict" : "another frame gives the other verdict"}.`
    : `In the reference frame (${r.reference_frame}) it holds in ${held} of the ${s.contexts} ${noun}; ` +
      `the verdict is the same in every frame for ${percent(s.invariance)} of them.`;
  return { state, line };
}

export function translationMatrix(result) {
  const names = result.translations.readings;
  const rho = result.translations.spearman;
  const at = (a, b) => (a === b ? 1 : rho[`${a}~${b}`] ?? rho[`${b}~${a}`] ?? null);
  return { names, cells: names.map(a => names.map(b => at(a, b))) };
}

export function disagreeingPairs(values, a, b, limit = 6) {
  const labels = Object.keys(values);
  const out = [];
  for (let i = 0; i < labels.length && out.length < limit; i++) {
    for (let j = i + 1; j < labels.length && out.length < limit; j++) {
      const p = values[labels[i]], q = values[labels[j]];
      const s = Math.sign(p[a] - q[a]), t = Math.sign(p[b] - q[b]);
      if (s && t && s !== t) out.push([labels[i], labels[j]]);
    }
  }
  return out;
}

function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/toml" }));
  const a = el("a", null, { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

class Runner {
  constructor() { this.worker = null; this.jobs = new Map(); this.next = 1; }
  start() {
    if (this.worker) return this.worker;
    this.worker = new Worker(new URL("./aphorism/worker.js", import.meta.url), { type: "module" });
    this.worker.onmessage = ({ data }) => {
      const job = this.jobs.get(data.id);
      if (!job) return;
      if (data.type === "progress") return job.progress?.(data);
      this.jobs.delete(data.id);
      if (data.type === "error") job.reject(Object.assign(new Error(data.message), { spec: data.spec }));
      else job.resolve(data);
    };
    this.worker.onerror = event => {
      event.preventDefault?.();
      const error = new Error(event.message || "The lab worker stopped.");
      for (const job of this.jobs.values()) job.reject(error);
      this.jobs.clear();
      this.worker?.terminate();
      this.worker = null;
    };
    return this.worker;
  }
  job(message, progress) {
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.jobs.set(id, { resolve, reject, progress });
      this.start().postMessage({ id, ...message });
    });
  }
  cancel() {
    this.worker?.terminate();
    this.worker = null;
    for (const job of this.jobs.values()) job.reject(Object.assign(new Error("Stopped."), { cancelled: true }));
    this.jobs.clear();
  }
}

function graphElement(data, { selected = null, onPick = null, width = 640 } = {}) {
  let model;
  try { model = toyModel(data, data.name ?? "toy model"); } catch { return null; }
  const g = layout(model, { width });
  const root = svg("svg", { viewBox: `0 0 ${g.width} ${g.height + 12}`, class: "lab-graph", role: "img",
    "aria-label": `Toy model with ${g.nodes.length} places; higher rows have higher rank` });
  const defs = root.appendChild(svg("defs"));
  const marker = defs.appendChild(svg("marker", { id: "lab-arrow", viewBox: "0 0 8 8", refX: "8", refY: "4",
    markerWidth: "6", markerHeight: "6", orient: "auto-start-reverse" }));
  marker.append(svg("path", { d: "M0,0 L8,4 L0,8 z", class: "lab-arrow" }));
  for (const { from, to } of g.edges) {
    const a = g.nodes[from], b = g.nodes[to];
    const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
    root.append(svg("line", { x1: a.x + (dx / len) * 13, y1: a.y + (dy / len) * 13, x2: b.x - (dx / len) * 14,
      y2: b.y - (dy / len) * 14, class: "lab-edge", "marker-end": "url(#lab-arrow)" }));
  }
  for (const node of g.nodes) {
    const group = root.appendChild(svg("g", { class: `lab-node${node.top ? " top" : ""}${node.name === selected ? " picked" : ""}`,
      transform: `translate(${node.x},${node.y})` }));
    const title = svg("title");
    title.textContent = `${node.name}: rank ${node.rank}${node.top ? ", top of a world" : ""}`;
    group.append(title, svg("circle", { r: "11" }));
    const label = group.appendChild(svg("text", { y: "24", "text-anchor": "middle" }));
    label.textContent = node.name.length > 14 ? `${node.name.slice(0, 13)}…` : node.name;
    if (onPick) {
      group.setAttribute("tabindex", "0");
      group.setAttribute("role", "button");
      group.addEventListener("click", () => onPick(node.name));
      group.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(node.name); } });
    }
  }
  return root;
}

function field(label, control, help) {
  const wrap = el("label", null, { class: "lab-field" });
  wrap.append(el("span", label), control);
  if (help) wrap.title = help;
  return wrap;
}

function select(options, value) {
  const node = el("select");
  for (const option of options) {
    const [v, text] = Array.isArray(option) ? option : [option, option];
    node.append(el("option", text, { value: v }));
  }
  node.value = value;
  return node;
}

function input(value = "", attrs = {}) {
  const node = el("input", null, { type: "text", ...attrs });
  node.value = value;
  return node;
}

export async function showLab(root, { signal, query } = {}) {
  const runner = new Runner();
  signal?.addEventListener("abort", () => runner.cancel());
  const state = { mode: "toy", toy: null, toyText: "", picked: null, lastResult: null, packOk: null };

  root.append(el("p", "Write a short claim about mathematics as a measurement, run it on Mathlib or on a toy model you " +
    "draw, and see which frames it survives. Or ask for the smallest model where it fails."),
    el("p", "Everything here is computed in your browser. A result is a computation, not one of the project's claims.", { class: "dim" }));

  const modelBox = root.appendChild(el("section", null, { class: "lab-section" }));
  modelBox.append(el("h2", "1. Model"));
  const modeSelect = select([["toy", "A toy model"], ["mathlib", "Mathlib (213 worlds)"]], "toy");
  const packLine = el("p", "", { class: "dim", role: "status" });
  modelBox.append(field("Run on", modeSelect), packLine);
  const toyBox = modelBox.appendChild(el("div", null, { class: "lab-toy" }));
  const graphBox = toyBox.appendChild(el("div", null, { class: "lab-graph-box" }));
  const toyTools = toyBox.appendChild(el("div", null, { class: "lab-row" }));
  const newName = input("", { placeholder: "new place name", "aria-label": "New place name", size: "16" });
  const addButton = el("button", "Add place", { type: "button" });
  const removeButton = el("button", "Remove picked place", { type: "button" });
  const toyExport = el("button", "Export model", { type: "button" });
  toyTools.append(newName, addButton, removeButton, toyExport);
  const pickHelp = el("p", "Click a place, then another: the first now uses the second (click the same pair again to " +
    "undo). Higher rows have higher rank; ringed places are world tops.", { class: "dim" });
  const toyText = el("textarea", null, { rows: "10", spellcheck: "false", class: "lab-code", "aria-label": "Toy model as TOML" });
  const toyError = el("p", "", { class: "lab-error", role: "status" });
  toyBox.append(pickHelp, toyText, toyError);

  const claimBox = root.appendChild(el("section", null, { class: "lab-section" }));
  claimBox.append(el("h2", "2. Claim"));
  const exampleSelect = el("select");
  exampleSelect.append(el("option", "Load an example…", { value: "" }));
  const exGroup = exampleSelect.appendChild(el("optgroup", null, { label: "Examples" }));
  for (const [file, label] of EXAMPLES) exGroup.append(el("option", label, { value: `file:${file}` }));
  const stGroup = exampleSelect.appendChild(el("optgroup", null, { label: "Stories from Aphorisms and frames" }));
  STORIES.forEach(([label], k) => stGroup.append(el("option", label, { value: `story:${k}` })));
  claimBox.append(field("Start from", exampleSelect));

  const f = {
    text: input("", { size: "48" }), note: input("", { size: "48" }),
    kind: select([["relation", "a relation (one statistic and a threshold)"], ["translations", "translations (do several measures agree?)"]], "relation"),
    statistic: select(STATISTICS, "share"), x: input("", { list: "lab-measures" }), y: input("", { list: "lab-measures" }),
    among: input("", { list: "lab-measures" }), versus: input("", { list: "lab-measures" }),
    at_least: input("", { size: "6" }), threshold: input("", { size: "6" }),
    verdict: select([["point", "point"], ["interval", "interval (bootstrap)"]], "point"), confidence: input("", { size: "6" }),
    contexts: select([["worlds", "each world"], ["whole", "the whole model"]], "worlds"), worlds: input("", { size: "30" }),
    measures: input("", { size: "40" }), cut: input("all", { size: "16" }),
    tieSmall: el("input", null, { type: "checkbox" }), tieLarge: el("input", null, { type: "checkbox" }),
  };
  const datalist = claimBox.appendChild(el("datalist", null, { id: "lab-measures" }));
  for (const m of [...MEASURE_NAMES, "folder:", "name:"]) datalist.append(el("option", null, { value: m }));
  const relationRows = el("div", null, { class: "lab-grid" });
  relationRows.append(field("Statistic", f.statistic, "spearman: rank correlation of x and y; share: the share of places with x at least at_least; mean: the mean of x"),
    field("x", f.x, MEASURES.closure), field("y (spearman)", f.y), field("among", f.among, "only places where this measure is 1"),
    field("versus", f.versus, "the difference between places with this measure 1 and the others"),
    field("at least (share)", f.at_least), field("Threshold", f.threshold, "the claim holds when the statistic is at least this"),
    field("Verdict", f.verdict), field("Confidence", f.confidence));
  const translationRows = el("div", null, { class: "lab-grid" });
  translationRows.append(field("Measures (comma separated)", f.measures));
  const ties = el("span", null, { class: "lab-ties" });
  ties.append(f.tieSmall, " small ", f.tieLarge, " large");
  const frameRows = el("div", null, { class: "lab-grid" });
  frameRows.append(field("Contexts", f.contexts), field("Only these worlds", f.worlds, "comma separated; empty for every world"),
    field("Cuts", f.cut, "\"all\" and depths, comma separated: each cut is a frame"), field("Tie-breaks", ties));
  claimBox.append(el("div", null, { class: "lab-grid" }));
  claimBox.lastChild.append(field("Claim in words", f.text), field("Kind", f.kind), field("Note", f.note));
  claimBox.append(relationRows, translationRows, frameRows);
  const measureHelp = el("details", null, { class: "lab-measure-help" });
  measureHelp.append(el("summary", "What the measures mean"));
  const dl = measureHelp.appendChild(el("dl"));
  for (const [m, about] of Object.entries(MEASURES)) dl.append(el("dt", m), el("dd", about));
  claimBox.append(measureHelp);

  const specDetails = claimBox.appendChild(el("details", null, { class: "lab-spec" }));
  specDetails.append(el("summary", "The claim as TOML (the file world/aphorism_spec.py reads)"));
  const specText = specDetails.appendChild(el("textarea", null, { rows: "12", spellcheck: "false", class: "lab-code", "aria-label": "Claim as TOML" }));
  const specRow = specDetails.appendChild(el("div", null, { class: "lab-row" }));
  const applyButton = el("button", "Apply TOML", { type: "button" });
  const exportButton = el("button", "Export TOML", { type: "button" });
  const importInput = el("input", null, { type: "file", accept: ".toml,text/plain", "aria-label": "Import a TOML file" });
  const linkButton = el("button", "Copy link", { type: "button" });
  specRow.append(applyButton, exportButton, el("span", "Import: "), importInput, linkButton);
  const claimError = claimBox.appendChild(el("p", "", { class: "lab-error", role: "status" }));

  const runBox = root.appendChild(el("section", null, { class: "lab-section" }));
  runBox.append(el("h2", "3. Run"));
  const runRow = runBox.appendChild(el("div", null, { class: "lab-row" }));
  const runButton = el("button", "Run", { type: "button", class: "primary" });
  const stopButton = el("button", "Stop", { type: "button" });
  stopButton.disabled = true;
  const runStatus = el("span", "", { role: "status", class: "dim" });
  runRow.append(runButton, stopButton, runStatus);
  const resultBox = runBox.appendChild(el("div", null, { class: "lab-result" }));

  const searchBox = root.appendChild(el("section", null, { class: "lab-section" }));
  searchBox.append(el("h2", "4. Look for a model"), el("p", "Is there a model where the claim fails, holds, or depends on the " +
    "frame? \"Smallest first\" tries every model with 2, 3, … places in turn (each place may use any earlier one, and " +
    "every value of the features the claim reads), so when nothing turns up you learn that no model of that size " +
    "exists. \"Change the toy\" makes small random changes to the toy above and keeps the smallest hit.", { class: "dim" }));
  const s = {
    target: select(Object.entries(TARGETS).map(([k, v]) => [k, v]), "fails"),
    mode: select([["exhaustive", "smallest first"], ["mutations", "change the toy"]], "exhaustive"),
    places: select(Array.from({ length: SEARCH_LIMITS.places[1] - 1 }, (_, k) => String(k + 2)), "5"),
    budget: input("200000", { size: "8" }), seed: input("1", { size: "4" }),
  };
  const searchGrid = searchBox.appendChild(el("div", null, { class: "lab-grid" }));
  searchGrid.append(field("Look for", s.target), field("How", s.mode), field("At most places", s.places),
    field("Models to try", s.budget), field("Seed", s.seed));
  const searchRow = searchBox.appendChild(el("div", null, { class: "lab-row" }));
  const searchButton = el("button", "Search", { type: "button", class: "primary" });
  const searchStop = el("button", "Stop", { type: "button" });
  searchStop.disabled = true;
  const searchStatus = el("span", "", { role: "status", class: "dim" });
  searchRow.append(searchButton, searchStop, searchStatus);
  const foundBox = searchBox.appendChild(el("div", null, { class: "lab-found" }));

  const syncKind = () => {
    const translations = f.kind.value === "translations";
    relationRows.hidden = translations;
    translationRows.hidden = !translations;
    f.y.disabled = f.statistic.value !== "spearman";
    f.versus.disabled = f.statistic.value === "spearman";
    f.at_least.disabled = f.statistic.value !== "share";
    f.confidence.disabled = f.verdict.value !== "interval";
  };
  const syncMode = () => {
    toyBox.hidden = state.mode !== "toy";
    modeSelect.value = state.mode;
    s.mode.querySelector('option[value="mutations"]').disabled = state.mode !== "toy";
    if (state.mode !== "toy" && s.mode.value === "mutations") s.mode.value = "exhaustive";
    if (state.mode === "mathlib") checkPack();
  };
  const fieldValues = () => Object.fromEntries(Object.entries(f).map(([k, node]) => [k, node.type === "checkbox" ? node.checked : node.value]));
  const currentSpec = () => withModel(specFromFields(fieldValues()), state.mode === "toy" ? state.toy : "mathlib");
  const writeSpecText = () => {
    try { specText.value = stringify(currentSpec()); } catch (e) { specText.value = `# ${e.message}`; }
  };
  const checkSpec = () => {
    try {
      validate(specFromFields(fieldValues()));
      claimError.textContent = "";
      return true;
    } catch (e) {
      claimError.textContent = e.message;
      return false;
    }
  };
  const fillFields = spec => {
    const values = fieldsFromSpec(spec);
    for (const [k, node] of Object.entries(f)) {
      if (node.type === "checkbox") node.checked = values[k];
      else node.value = values[k];
    }
    syncKind();
  };

  const drawToy = () => {
    graphBox.replaceChildren();
    if (!state.toy) return;
    const graph = graphElement(state.toy, { selected: state.picked, onPick: name => {
      if (state.picked === null) { state.picked = name; return drawToy(); }
      if (state.picked === name) { state.picked = null; return drawToy(); }
      setToy(toggleUse(state.toy, state.picked, name), { keepPick: false });
    } });
    if (graph) graphBox.append(graph);
  };
  const setToy = (data, { keepPick = false, writeText = true } = {}) => {
    try {
      toyModel(data, data.name ?? "toy model");
      toyError.textContent = "";
    } catch (e) {
      toyError.textContent = `Not applied: ${e.message}`;
      if (!writeText) return false;
      state.picked = null;
      drawToy();
      return false;
    }
    state.toy = data;
    if (!keepPick) state.picked = null;
    if (writeText) toyText.value = stringify(data);
    drawToy();
    writeSpecText();
    return true;
  };
  let toyTimer = 0;
  toyText.addEventListener("input", () => {
    clearTimeout(toyTimer);
    toyTimer = setTimeout(() => {
      try { setToy(parse(toyText.value), { writeText: false }); } catch (e) { toyError.textContent = e.message; }
    }, 300);
  });
  addButton.onclick = () => {
    const name = newName.value.trim();
    if (!/^[A-Za-z_][\w.']*$/u.test(name)) { toyError.textContent = "A place name starts with a letter or _ and has no spaces."; return; }
    if (state.toy.places[name]) { toyError.textContent = `${name} is already a place.`; return; }
    newName.value = "";
    setToy(addPlace(state.toy, name));
  };
  removeButton.onclick = () => {
    if (!state.picked) { toyError.textContent = "Pick a place first."; return; }
    if (Object.keys(state.toy.places).length <= 1) { toyError.textContent = "A toy model needs at least one place."; return; }
    setToy(removePlace(state.toy, state.picked));
  };
  toyExport.onclick = () => download("toy-model.toml", stringify(state.toy));

  async function checkPack() {
    if (state.packOk !== null) return state.packOk;
    packLine.textContent = "Looking for the Mathlib pack…";
    try {
      const response = await fetch(PACK_META, { signal });
      if (!response.ok) throw new Error(String(response.status));
      const meta = await response.json();
      state.packOk = true;
      packLine.textContent = `Mathlib pack: ${meta.places.toLocaleString("en")} places, ${Object.keys(meta.worlds).length} worlds ` +
        "(about 7 MB, loaded on the first run).";
    } catch {
      if (signal?.aborted) return false;
      state.packOk = false;
      packLine.replaceChildren("The Mathlib pack is not in this copy. Build it once with ", el("code", PACK_COMMAND),
        ", or use a toy model.");
    }
    return state.packOk;
  }

  async function loadToyFile(name) {
    const response = await fetch(new URL(name, EXAMPLES_DIR), { signal });
    if (!response.ok) throw new Error(`${name} could not be loaded (${response.status}).`);
    return parse(await response.text());
  }
  async function applySpec(spec, toy = null) {
    let model = spec.model ?? "mathlib";
    if (typeof model === "string" && model !== "mathlib") model = await loadToyFile(model);
    if (toy) model = toy;
    if (model === "mathlib") state.mode = "mathlib";
    else { state.mode = "toy"; setToy(model); }
    const { model: _drop, ...rest } = spec;
    fillFields(rest);
    syncMode();
    writeSpecText();
    checkSpec();
    resultBox.replaceChildren();
    foundBox.replaceChildren();
  }

  exampleSelect.onchange = async () => {
    const value = exampleSelect.value;
    exampleSelect.value = "";
    try {
      if (value.startsWith("file:")) await applySpec(await loadToyFile(value.slice(5)));
      else if (value.startsWith("story:")) {
        const spec = STORIES[Number(value.slice(6))][1];
        await applySpec(spec);
      }
    } catch (e) { claimError.textContent = e.message; }
  };
  for (const node of Object.values(f)) node.addEventListener("input", () => { syncKind(); writeSpecText(); checkSpec(); });
  for (const node of Object.values(f)) node.addEventListener("change", () => { syncKind(); writeSpecText(); checkSpec(); });
  modeSelect.onchange = () => {
    state.mode = modeSelect.value;
    if (state.mode === "toy" && !state.toy) setToy({ name: "my toy", places: { a: { uses: [] }, b: { uses: ["a"] } } });
    syncMode();
    writeSpecText();
  };
  applyButton.onclick = async () => {
    try {
      const data = parse(specText.value);
      if (data.places && !data.text) { state.mode = "toy"; setToy(data); syncMode(); return; }
      await applySpec(data);
    } catch (e) { claimError.textContent = e.message; }
  };
  exportButton.onclick = () => download("aphorism.toml", stringify(currentSpec()));
  importInput.onchange = async () => {
    const file = importInput.files?.[0];
    if (!file) return;
    try {
      const data = parse(await file.text());
      if (data.places && !data.text) { state.mode = "toy"; setToy(data); syncMode(); }
      else await applySpec(data);
    } catch (e) { claimError.textContent = e.message; }
    importInput.value = "";
  };
  linkButton.onclick = async () => {
    const hash = routeHash("lab", {}, new URLSearchParams({ s: encodeShare(currentSpec()) }));
    const url = new URL(hash, location.href).href;
    try {
      await navigator.clipboard.writeText(url);
      claimError.textContent = "Link copied.";
    } catch {
      claimError.replaceChildren("Copy this link: ", el("code", url));
    }
  };

  const busy = (on, which) => {
    runButton.disabled = on;
    searchButton.disabled = on;
    (which === "run" ? stopButton : searchStop).disabled = !on;
  };
  stopButton.onclick = searchStop.onclick = () => runner.cancel();

  runButton.onclick = async () => {
    if (!checkSpec()) return;
    const spec = currentSpec();
    if (state.mode === "mathlib" && !(await checkPack())) { runStatus.textContent = `Build the pack first: ${PACK_COMMAND}`; return; }
    busy(true, "run");
    resultBox.replaceChildren();
    runStatus.textContent = state.mode === "mathlib" ? "Loading Mathlib and measuring…" : "Measuring…";
    try {
      const { result } = await runner.job({ type: "run", spec, toy: state.mode === "toy" ? state.toy : null },
        ({ done, of }) => { runStatus.textContent = `Measured ${done} of ${of} contexts…`; });
      state.lastResult = result;
      runStatus.textContent = `Done in ${result.seconds} s.`;
      showResult(resultBox, result, state.mode);
    } catch (e) {
      runStatus.textContent = e.cancelled ? "Stopped." : "";
      if (!e.cancelled) resultBox.replaceChildren(el("p", e.message, { class: "lab-error" }));
    } finally {
      busy(false, "run");
    }
  };

  searchButton.onclick = async () => {
    if (!checkSpec()) return;
    const spec = specFromFields(fieldValues());
    const mode = s.mode.value;
    const budget = Math.max(1, Math.min(Number(s.budget.value) || 0, mode === "mutations" ? SEARCH_LIMITS.mutationBudget : SEARCH_LIMITS.budget));
    s.budget.value = String(budget);
    const options = mode === "mutations" ? { target: s.target.value, budget, seed: Number(s.seed.value) || 1 }
      : { target: s.target.value, maxPlaces: Number(s.places.value), budget };
    busy(true, "search");
    foundBox.replaceChildren();
    searchStatus.textContent = "Searching…";
    try {
      const { search } = await runner.job({ type: "search", spec, mode, start: state.toy, options }, step => {
        searchStatus.textContent = step.type === "better" ? `Found one with ${step.places} places; looking for a smaller one… (${step.tries} tries)`
          : step.places ? `Tried ${step.tries.toLocaleString("en")} models; now ${step.places} places (${step.done.toLocaleString("en")} of ${step.space.toLocaleString("en")})…`
            : `Tried ${step.tries.toLocaleString("en")} models…`;
      });
      searchStatus.textContent = `Tried ${search.tries.toLocaleString("en")} models.`;
      showFound(search, options, mode);
    } catch (e) {
      searchStatus.textContent = e.cancelled ? "Stopped." : e.message;
    } finally {
      busy(false, "search");
    }
  };

  function showFound(search, options, mode) {
    const target = TARGETS[options.target];
    if (search.found) {
      const { model, places, edges, result } = search.found;
      foundBox.append(el("p", `Found ${target}: ${places} places, ${edges} uses.`, { class: "lab-hit" }));
      const graph = graphElement(model, { width: 420 });
      if (graph) foundBox.append(graph);
      const reading = readResult(result);
      foundBox.append(el("p", reading.line));
      const open = el("button", "Open it in the editor", { type: "button" });
      open.onclick = () => {
        state.mode = "toy";
        setToy(model);
        syncMode();
        modelBox.scrollIntoView({ behavior: "smooth", block: "start" });
      };
      foundBox.append(open);
      return;
    }
    if (mode === "mutations") {
      foundBox.append(el("p", `No change of the toy within ${options.budget.toLocaleString("en")} tries gave ${target}. ` +
        "Random changes prove nothing; try \"smallest first\" for a complete answer at small sizes."));
      return;
    }
    const covered = search.covered ?? [];
    const largest = covered.at(-1)?.places;
    const total = covered.reduce((a, c) => a + c.models, 0);
    if (largest) {
      foundBox.append(el("p", `There is no ${target.replace(/^a model/, "model")} with at most ${largest} places: all ` +
        `${total.toLocaleString("en")} candidate models were tried (every way of choosing who uses whom, and every ` +
        "value of the features the claim reads).", { class: "lab-none" }));
      foundBox.append(el("p", "This is a finite check over small models, not a proof for larger ones.", { class: "dim" }));
    }
    if (search.stoppedAt) {
      foundBox.append(el("p", `The budget ran out while trying models with ${search.stoppedAt} places. Raise "Models to try" ` +
        "or lower the number of places.", { class: "dim" }));
    }
  }

  showProofs(root.appendChild(el("section", null, { class: "lab-section" })), { el, signal });

  modeSelect.value = state.mode;
  syncKind();
  const shared = query?.get("s");
  try {
    if (shared) await applySpec(decodeShare(shared));
    else await applySpec(await loadToyFile(EXAMPLES[0][0]));
  } catch (e) {
    claimError.textContent = `Could not open the claim: ${e.message}`;
    if (!state.toy) setToy({ name: "my toy", places: { a: { uses: [] }, b: { uses: ["a"] } } });
    syncMode();
  }
}

function chip(state) {
  return el("span", STATE_LABELS[state], { class: `lab-chip ${state}` });
}

export function showResult(box, result, mode) {
  const reading = readResult(result);
  const head = box.appendChild(el("div", null, { class: "lab-headline" }));
  head.append(chip(reading.state), el("strong", ` “${result.spec.text}”`));
  box.append(el("p", reading.line));
  if (result.translations) return showTranslations(box, result);
  if (result.reference_values?.n) {
    const r = result.reference_values;
    box.append(el("p", `Values in the reference frame: lowest ${fixed(r.min)}, median ${fixed(r.median)}, highest ` +
      `${fixed(r.max)}; threshold ${result.threshold}.`, { class: "dim" }));
  }
  if (result.frames.length > 1) {
    box.append(el("h3", "Frame grid"));
    box.append(frameGridElement(frameCells(result.per_context, result.threshold, result.reference_frame),
      { noun: contextNoun(result) }));
  }
  if (result.contexts > 1) {
    box.append(el("h3", "Each context in the reference frame"));
    const strip = box.appendChild(el("div", null, { class: "lab-strip" }));
    const entries = Object.entries(result.per_context).map(([ctx, frames]) => [ctx, frames[result.reference_frame]])
      .sort((a, b) => (a[1] ?? -Infinity) - (b[1] ?? -Infinity));
    for (const [ctx, value] of entries) {
      let state = value === null ? "none" : value >= result.threshold ? "holds" : "fails";
      if (result.per_context_ci) {
        const ci = result.per_context_ci[ctx][result.reference_frame];
        state = ci === null || ci.ci === null ? "undecided" : ci.ci[0] > result.threshold ? "holds" : ci.ci[1] < result.threshold ? "fails" : "undecided";
      }
      const tag = mode === "mathlib" ? "a" : "span";
      const cell = strip.appendChild(el(tag, null, { class: `lab-cell ${state}`, title: `${ctx}: ${value === null ? "no value" : value}` }));
      if (tag === "a") cell.setAttribute("href", routeHash("world", { id: ctx }));
    }
    box.append(el("p", "Sorted from the lowest value to the highest; green holds, red fails" +
      (result.per_context_ci ? ", violet undecided at this confidence." : ".") +
      (mode === "mathlib" ? " Each cell opens its world." : ""), { class: "dim" }));
  }
  if (result.notes?.length) box.append(el("p", `Notes: ${result.notes.join(" ")}`, { class: "dim" }));
  box.append(el("p", `Model: ${result.model.label}, ${result.model.places.toLocaleString("en")} places; frames tried: ` +
    `${result.frames.join("; ")}.`, { class: "dim" }));
}

function showTranslations(box, result) {
  const { names, cells } = translationMatrix(result);
  box.append(el("h3", "How the translations agree"));
  const table = box.appendChild(el("table", null, { class: "lab-heat" }));
  const head = table.appendChild(el("tr"));
  head.append(el("th", "ρ"));
  for (const n of names) head.append(el("th", n));
  names.forEach((a, i) => {
    const row = table.appendChild(el("tr"));
    row.append(el("th", a));
    cells[i].forEach(v => {
      const td = row.appendChild(el("td", fixed(v)));
      if (v !== null) td.style.setProperty("--rho", String(v));
      td.title = v === null ? "no value" : `Spearman ρ ${v}`;
    });
  });
  box.append(el("p", "Spearman's ρ between two translations: 1 means they order the units the same way. Even close to " +
    "1, single pairs can still be ordered the opposite way.", { class: "dim" }));
  if (names.length < 2) return;
  box.append(el("h3", "Two translations side by side"));
  const pick = el("div", null, { class: "lab-row" });
  const a = select(names, names[0]), b = select(names, names[1]);
  pick.append(field("Across", a), field("Up", b));
  box.append(pick);
  const plotBox = box.appendChild(el("div"));
  const draw = () => {
    plotBox.replaceChildren(scatter(result.values, a.value, b.value));
    const pairs = disagreeingPairs(result.values, a.value, b.value);
    if (pairs.length) plotBox.append(el("p", `They order these pairs the opposite way: ${pairs.map(p => p.join(" / ")).join("; ")}.`, { class: "dim" }));
  };
  a.onchange = b.onchange = draw;
  draw();
}

function scatter(values, a, b) {
  const w = 420, h = 260, pad = 34;
  const points = Object.entries(values).map(([label, v]) => [label, v[a], v[b]]);
  const xs = points.map(p => p[1]), ys = points.map(p => p[2]);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)], [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  const sx = v => pad + ((v - x0) / (x1 - x0 || 1)) * (w - 2 * pad);
  const sy = v => h - pad - ((v - y0) / (y1 - y0 || 1)) * (h - 2 * pad);
  const root = svg("svg", { viewBox: `0 0 ${w} ${h}`, class: "lab-scatter", role: "img", "aria-label": `${b} against ${a}` });
  root.append(svg("line", { x1: pad, y1: h - pad, x2: w - pad, y2: h - pad, class: "axis" }),
    svg("line", { x1: pad, y1: pad, x2: pad, y2: h - pad, class: "axis" }));
  const label = (text, attrs) => { const t = svg("text", attrs); t.textContent = text; return t; };
  root.append(label(a, { x: w / 2, y: h - 6, "text-anchor": "middle" }), label(b, { x: 10, y: h / 2, transform: `rotate(-90 10 ${h / 2})`, "text-anchor": "middle" }),
    label(String(x0), { x: pad, y: h - pad + 14, "text-anchor": "start" }), label(String(x1), { x: w - pad, y: h - pad + 14, "text-anchor": "end" }),
    label(String(y0), { x: pad - 4, y: h - pad, "text-anchor": "end" }), label(String(y1), { x: pad - 4, y: pad + 4, "text-anchor": "end" }));
  for (const [name, x, y] of points) {
    const dot = root.appendChild(svg("circle", { cx: sx(x), cy: sy(y), r: "4", class: "dot" }));
    const title = svg("title");
    title.textContent = `${name}: ${a} ${x}, ${b} ${y}`;
    dot.append(title);
  }
  return root;
}

