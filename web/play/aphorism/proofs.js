import { runJob } from "../workbench/provider.js";
import { isShowcase, showcaseTag } from "../showcase.js";

export const PROOF_CLOSERS = Object.freeze(["simp", "simp [*]", "simp_all", "aesop", "exact?", "norm_num", "norm_num [*]",
  "omega", "linarith", "decide"]);
export const PROOF_LIMITS = Object.freeze({ checkpoints: 12, closers: 3, budgets: 2, maxBudget: 400000 });
export const PROOF_RESULTS = Object.freeze(["one-plus-one"]);
export const PROOF_COMMAND = "py -3 -I world/aphorism_proof.py run lab/specs/<id>.toml";

const RESULTS_DIR = new URL("../../../lab/results/", import.meta.url);

export class ProofFormError extends Error {}

export function proofSpecFromForm({ id, theorem, checkpoints, closers, budgets }) {
  const spec = { id: String(id ?? "").trim().toLowerCase(), theorem: String(theorem ?? "").trim() };
  if (!/^[a-z0-9][a-z0-9-]{0,63}$/.test(spec.id)) throw new ProofFormError("The name uses lower-case letters, digits and dashes.");
  if (!spec.theorem) throw new ProofFormError("Write the theorem as a Lean statement.");
  spec.checkpoints = String(checkpoints ?? "").split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
    const bar = line.indexOf(" | ");
    return bar < 0 ? { statement: line } : { statement: line.slice(0, bar).trim(), sentence: line.slice(bar + 3).trim() };
  });
  const last = spec.checkpoints.at(-1)?.statement;
  const total = spec.checkpoints.length + (last === spec.theorem ? 0 : 1);
  if (total > PROOF_LIMITS.checkpoints) throw new ProofFormError(`At most ${PROOF_LIMITS.checkpoints} checkpoints, the theorem included.`);
  if (!closers?.length || closers.length > PROOF_LIMITS.closers) throw new ProofFormError(`Pick 1 to ${PROOF_LIMITS.closers} closers.`);
  if (closers.some(c => !PROOF_CLOSERS.includes(c))) throw new ProofFormError("Unknown closer.");
  spec.closers = [...closers];
  const b = String(budgets ?? "").split(",").map(s => s.trim()).filter(Boolean).map(Number);
  if (!b.length || b.length > PROOF_LIMITS.budgets || b.some(x => !Number.isInteger(x) || x < 1 || x > PROOF_LIMITS.maxBudget) || new Set(b).size !== b.length) {
    throw new ProofFormError(`Budgets: 1 or ${PROOF_LIMITS.budgets} different whole numbers of heartbeats up to ${PROOF_LIMITS.maxBudget.toLocaleString("en")}.`);
  }
  spec.budgets = b;
  return spec;
}

export function proofSummary(result) {
  const rows = result.summary.map(s => ({
    closer: s.closer, budget: s.budget, spread: s.spread,
    text: s.spread === null ? "does not reach the theorem"
      : s.spread[0] === s.spread[1] ? `k = ${s.spread[0]}` : `k from ${s.spread[0]} to ${s.spread[1]} (depends on the order)`,
  }));
  const closing = result.frames.filter(f => f.closes);
  const best = closing.length ? closing.reduce((a, f) => (f.k < a.k ? f : a)) : null;
  return { rows, best, chain: best ? best.chain.map(i => result.checkpoints[i]) : [],
    dropped: best ? best.dropped.map(i => result.checkpoints[i]) : [],
    line: best ? `With ${best.closer} at ${best.budget.toLocaleString("en")} heartbeats, ${best.k} of the ` +
      `${result.checkpoints.length} checkpoints ${best.k === 1 ? "is" : "are"} enough to reach the theorem (an upper bound from a greedy merge, ` +
      "not a proven minimum)." : "No closer reached the theorem from these checkpoints within its budget." };
}

export function proofCard(make, result) {
  const card = make("article", null, { class: "story-card proof-card" });
  const s = proofSummary(result);
  card.append(make("h3", result.theorem, { class: "proof-theorem" }), make("p", s.line, { class: "story-kind" }));
  const table = card.appendChild(make("table", null, { class: "proof-table" }));
  const head = table.appendChild(make("tr"));
  head.append(make("th", "Closer"), make("th", "Heartbeats"), make("th", "Checkpoints needed"));
  for (const row of s.rows) {
    const tr = table.appendChild(make("tr", null, { class: row.spread === null ? "proof-open" : "proof-closed" }));
    tr.append(make("td", row.closer), make("td", row.budget.toLocaleString("en")), make("td", row.text));
  }
  if (s.best) {
    card.append(make("p", "The chain that is left:", { class: "dim" }));
    const ol = card.appendChild(make("ol", null, { class: "proof-chain" }));
    for (const c of s.chain) ol.append(make("li", c.sentence ? `${c.sentence} — ${c.statement}` : c.statement));
    if (s.dropped.length) {
      card.append(make("p", `Dropped as not needed by ${s.best.closer}: ${s.dropped.map(c => (c.sentence ?? c.statement).replace(/\.$/, "")).join("; ")}.`, { class: "dim" }));
    }
  }
  card.append(make("p", `${result.runs.length} Lean runs, ${result.seconds} s; Lean ${result.versions?.toolchain ?? "?"}, ` +
    `Mathlib ${String(result.versions?.mathlib ?? "?").slice(0, 10)}. ${result.notes.join("; ")}.`, { class: "dim" }));
  return card;
}

export async function showProofs(root, { el, signal }) {
  root.append(el("h2", "5. Proofs"), el("p", "How many sentences does a proof need? Give a theorem and a chain of " +
    "checkpoints leading to it. A fixed closer (for example simp) tries to bridge each gap within a heartbeat budget; " +
    "checkpoints it can do without are dropped one at a time. Lean decides every gap; whether a sentence says what its " +
    "statement says is your call.", { class: "dim" }));
  const saved = root.appendChild(el("div", null, { class: "story-cards" }));
  for (const id of PROOF_RESULTS) {
    try {
      const response = await fetch(new URL(`${id}.json`, RESULTS_DIR), { signal });
      if (!response.ok) continue;
      saved.append(proofCard(el, await response.json()));
    } catch {
      if (signal?.aborted) return;
    }
  }
  const form = root.appendChild(el("div", null, { class: "lab-grid" }));
  const id = el("input", null, { type: "text", size: "16", "aria-label": "Name" });
  id.value = "my-proof";
  const theorem = el("input", null, { type: "text", size: "40", "aria-label": "Theorem", placeholder: "(1 : ℕ) + 1 = 2" });
  const budgets = el("input", null, { type: "text", size: "16", "aria-label": "Budgets" });
  budgets.value = "20000, 200000";
  const wrap = (label, node) => { const l = el("label", null, { class: "lab-field" }); l.append(el("span", label), node); return l; };
  form.append(wrap("Name", id), wrap("Theorem (Lean)", theorem), wrap("Heartbeat budgets", budgets));
  const checkpoints = el("textarea", null, { rows: "6", spellcheck: "false", class: "lab-code", "aria-label": "Checkpoints",
    placeholder: "(1 : ℕ) + 1 = Nat.succ 1 | So one plus one is the successor of one." });
  root.append(wrap("Checkpoints, one per line: a Lean statement, then optionally \" | \" and the sentence it stands for", checkpoints));
  const closerRow = root.appendChild(el("div", null, { class: "lab-row" }));
  closerRow.append(el("span", `Closers (up to ${PROOF_LIMITS.closers}):`));
  const boxes = PROOF_CLOSERS.map(c => {
    const box = el("input", null, { type: "checkbox", value: c });
    box.checked = c === "simp" || c === "aesop";
    const label = el("label");
    label.append(box, ` ${c}`);
    closerRow.append(label);
    return box;
  });
  const row = root.appendChild(el("div", null, { class: "lab-row" }));
  const send = el("button", "Measure with Lean", { type: "button", class: "primary" });
  const status = el("span", "", { role: "status", class: "dim" });
  row.append(send, ...(isShowcase() ? [showcaseTag("a check provider to measure with Lean")] : []), status);
  const out = root.appendChild(el("div", null, { class: "story-cards" }));
  send.onclick = async () => {
    let spec;
    try {
      spec = proofSpecFromForm({ id: id.value, theorem: theorem.value, checkpoints: checkpoints.value,
        closers: boxes.filter(b => b.checked).map(b => b.value), budgets: budgets.value });
    } catch (e) {
      status.textContent = e.message;
      return;
    }
    send.disabled = true;
    out.replaceChildren();
    try {
      const reply = await runJob("/api/aphorism-proof", { spec, environment: "mathlib" }, update => {
        status.textContent = update.state === "queued" ? `Waiting for Lean (position ${update.position ?? 0})…`
          : update.state === "running" ? `Lean is checking the gaps (${update.runs ?? 0} runs so far)…` : "";
      }, { signal });
      if (!reply) return;
      if (reply.state === "done") {
        status.textContent = `Done in ${reply.seconds} s.`;
        out.append(proofCard(el, reply.result));
      } else {
        status.textContent = reply.state === "failed" ? `Not finished: ${reply.limit ? `the ${reply.limit} limit` : reply.detail ?? reply.error}.` : reply.state;
      }
    } catch (e) {
      if (signal?.aborted) return;
      status.textContent = `${e.message.replace(/\.?$/, ".")} Measuring proofs needs the check provider; locally you can also run ${PROOF_COMMAND}.`;
    } finally {
      send.disabled = false;
    }
  };
}
