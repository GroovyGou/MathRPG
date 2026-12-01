import { el } from "./quest.js";

export const REGISTRY = new URL("../../claims/registry.json", import.meta.url);
export const CONJECTURES = new URL("../../claims/conjectures.json", import.meta.url);
export const TEST_STATE_LABEL = { registered: "registered, design locked", planned: "planned", none: "no test yet" };

export function showConjectures(root, data) {
  root.append(el("h3", "Open conjectures"));
  if (data.about) root.append(el("p", data.about, { class: "dim" }));
  const cards = root.appendChild(el("div", null, { class: "story-cards" }));
  for (const c of data.conjectures ?? []) {
    const item = cards.appendChild(el("article", null, { class: "story-card" }));
    item.append(el("h3", `${c.id}. ${c.text}`), el("p", "conjecture", { class: "story-kind" }),
      el("p", `Basis: ${c.basis}`),
      el("p", `Test: ${TEST_STATE_LABEL[c.test?.state] ?? c.test?.state}. ${c.test?.note ?? ""}`, { class: "dim" }),
      el("p", `Since ${c.since}`, { class: "dim" }));
  }
}

export const KIND_ORDER = ["Lean-checked", "computed", "translation", "frame", "known", "reading"];
export const KIND_LABEL = {
  "Lean-checked": "Lean-checked", computed: "Computed", translation: "Translation",
  frame: "Frame", known: "Known", reading: "Reading",
};
export const STATUS_LABEL = {
  proved: "proved", holds: "holds", fails: "fails", "frame-dependent": "depends on the frame",
  undecided: "undecided", measured: "measured",
};

export function valueText(value) {
  if (Array.isArray(value)) return value.map(valueText).join(", ");
  if (typeof value === "number" && !Number.isInteger(value)) return String(Number(value.toPrecision(4)));
  return String(value);
}

export function evidenceText(evidence) {
  const where = evidence.path ? evidence.path.join("/") : evidence.paths ? "several values" : "sum";
  return `${evidence.file} (${where})`;
}

export function groupClaims(claims) {
  return KIND_ORDER.map(kind => [kind, claims.filter(c => c.kind === kind)]).filter(([, list]) => list.length);
}

export async function showClaims(root, { signal } = {}) {
  root.append(el("p", "Every public claim of the project, sorted by kind. Only the Lean kernel decides what is " +
    "proved; the other kinds are measurements, translations, frames or readings, and each says so. Every value is " +
    "recomputed from its evidence by tools/claims.py check."));
  const status = root.appendChild(el("p", "Loading the claims…", { role: "status" }));
  let data;
  try {
    const response = await fetch(REGISTRY, { signal });
    if (!response.ok) throw new Error(`The claims could not be loaded (${response.status}).`);
    data = await response.json();
  } catch (error) {
    if (!signal?.aborted) status.textContent = error.message;
    return;
  }
  if (signal?.aborted) return;
  status.remove();
  if (data.novelty) root.append(el("p", data.novelty, { class: "dim" }));
  for (const [kind, list] of groupClaims(data.claims)) {
    root.append(el("h3", KIND_LABEL[kind]));
    const cards = root.appendChild(el("div", null, { class: "story-cards" }));
    for (const c of list) {
      const item = cards.appendChild(el("article", null, { class: "story-card" }));
      item.append(el("h3", `${c.id}. ${c.text}`), el("p", STATUS_LABEL[c.status] ?? c.status, { class: "story-kind" }));
      if (c.detail) item.append(el("p", c.detail));
      item.append(el("p", `Value: ${valueText(c.value)}`),
        el("p", `Evidence: ${evidenceText(c.evidence)}`, { class: "dim" }),
        el("p", `Reproduce: ${c.command}`, { class: "dim" }),
        el("p", `Since ${c.since}`, { class: "dim" }));
      for (const route of c.also_on ?? []) {
        const line = el("p", null, { class: "dim" });
        line.append(el("a", "Shown also here", { href: route }));
        item.append(line);
      }
    }
  }
  try {
    const response = await fetch(CONJECTURES, { signal });
    if (response.ok && !signal?.aborted) showConjectures(root, await response.json());
  } catch (error) {
    if (!signal?.aborted) root.append(el("p", "The open conjectures could not be loaded.", { class: "dim" }));
  }
}
