export const CLASSES = Object.freeze(["0", "Π1", "Π2", "Π3+", "Σ"]);
export const HIDDEN_CAP = 12;
const repository = new URL("../../", import.meta.url);
const sources = { audit: "rank/statement-audit.json", forms: "rank/statement-forms.json" };
let loading = null;

const round = (x, digits) => {
  const f = 10 ** digits;
  return Math.round(x * f) / f;
};
const number = x => Number(x).toLocaleString("en");

export function splitLabel(label) {
  if (label === "-" || label === "?") return [label, null];
  if (label === "0") return ["0", 0];
  return [label[0], Number(label.slice(1))];
}

export function normaliseLabel(text) {
  const label = String(text ?? "").trim().replace(/^P/i, "Π").replace(/^S/i, "Σ");
  return /^(0|[ΠΣ][1-9]\d*)$/.test(label) ? label : null;
}

const pairs = rows => new Map((rows ?? []).map(([k, v]) => [k, v]));

export function standing(dist, label, hidden = null) {
  const [, n] = splitLabel(label);
  const total = dist?.levelled ?? 0;
  if (n === null || !total) return null;
  const ns = pairs(dist.n);
  let below = 0;
  for (const [k, c] of ns) if (Number(k) < n) below += c;
  const same = ns.get(n) ?? 0;
  const out = {
    levelled: total,
    below: round(below / total, 6),
    at_least: round((total - below) / total, 6),
    percentile: round(100 * (below + same / 2) / total, 2),
    label_share: round((pairs(dist.labels).get(label) ?? 0) / total, 6),
  };
  if (hidden !== null && hidden !== undefined) {
    const hs = pairs(dist.hidden), h = Math.min(hidden, dist.hidden_cap ?? HIDDEN_CAP);
    let lower = 0;
    for (const [k, c] of hs) if (Number(k) < h) lower += c;
    out.hidden_percentile = round(100 * (lower + (hs.get(h) ?? 0) / 2) / total, 2);
  }
  return out;
}

export function rarity(share) {
  if (share === null || share === undefined) return "unknown";
  return share >= 0.05 ? "common" : share >= 0.005 ? "uncommon" : "rare";
}

export function refutation(label) {
  const [kind, n] = splitLabel(label);
  if (n === null) return { refute: "Nothing to refute: this place is data, a type or a structure, not a statement.",
    prove: "", moves: [] };
  if (n === 0) return { refute: "No quantifier as written: it is one claim about fixed objects. Showing that claim " +
    "false refutes it; there is no instance to search for.", prove: "A proof shows the claim itself.", moves: [] };
  const first = kind === "Π" ? "refuter" : "prover";
  const moves = Array.from({ length: n }, (_, k) => ((k % 2 === 0) === (first === "refuter") ? "refuter" : "prover"));
  if (label === "Π1") return { refute: "One counterexample refutes it: a single instance where the claim fails.",
    prove: "A proof must cover every instance.", moves };
  if (label === "Σ1") return { refute: "A refutation must show that no instance works.",
    prove: "One witness proves it: a single instance where the claim holds.", moves };
  if (label === "Π2") return { refute: "One counterexample point refutes it: an input for which no witness exists. " +
    "Showing that no witness exists is itself a claim about every candidate.",
  prove: "A proof gives a witness function: for each input, a witness.", moves };
  if (label === "Σ2") return { refute: "A refutation gives a function that answers every candidate with a counterexample.",
    prove: "A proof gives one witness, and then must cover every instance for that witness.", moves };
  return { refute: `A game of ${n} moves, the ${first} moving first. A refutation is a winning strategy for the ` +
    "refuter: a counterexample for each universal block, chosen from the moves before it.",
  prove: "A proof is a winning strategy for the prover: a witness function for each existential block, chosen from " +
    "the moves before it.", moves };
}

export function notesFor(form) {
  const out = [];
  if (form.mixed) out.push("Its deepest paths start with both kinds (a top-level and, or, implication or iff of a ∀ " +
    "and a ∃ side); in prenex form it is one level higher on both sides.");
  if (form.hidden) out.push(`${form.hidden} hidden ${form.hidden !== 1 ? "leaves" : "leaf"}: defined predicates that ` +
    "could add quantifiers if unfolded. The level is that of the statement as written, a floor of what a full " +
    "unfolding would ask.");
  if (form.q_fun) {
    out.push(`${form.q_fun} quantifier${form.q_fun !== 1 ? "s" : ""} over functions or sets (level ` +
      `${form.fun_label || "0"} counting only those): a witness or a counterexample may have to be a function or a ` +
      "set, not a number.");
  } else if (!["-", "?", "0"].includes(form.label)) {
    out.push("Every quantifier ranges over first-order objects or types as written (numbers, points, structures, " +
      "instances): a counterexample is an object, not a function or a set. Structures that carry a set are counted " +
      "as objects, so this is a lower bound on quantification over sets.");
  }
  return out;
}

export function audit(form, mathlib, area = null, areaDist = null, extra = {}) {
  const label = form.label;
  const out = { form, refutation: refutation(label), notes: ["-", "?"].includes(label) ? [] : notesFor(form) };
  if (["-", "?"].includes(label)) return out;
  if (mathlib) {
    const s = standing(mathlib, label, form.hidden);
    out.mathlib = s;
    out.rarity = s ? rarity(s.label_share) : "unknown";
  }
  if (area && areaDist) out.area = { area, ...(standing(areaDist, label, form.hidden) ?? {}) };
  for (const [key, dist] of Object.entries(extra)) out[key] = standing(dist, label, form.hidden);
  return out;
}

export function pct(x) {
  if (x === null || x === undefined) return "?";
  return x >= 0.001 || x === 0 ? `${(100 * x).toFixed(1)} %` : `${(100 * x).toFixed(3)} %`;
}

export function auditLines(name, a) {
  const f = a.form;
  if (["-", "?"].includes(f.label)) {
    return [`${name}: no level (${f.label === "-" ? "data, a type or a structure" : "a reading error"}).`];
  }
  let head = `${name}: ${f.label}${f.mixed ? " (mixed)" : ""}, ${f.hidden} hidden, ${f.quantifiers} quantifiers`;
  head += f.q_fun ? `, over functions or sets ${f.fun_label}` : ", none over functions or sets";
  const lines = [head + "."];
  const m = a.mathlib;
  if (m) {
    const n = splitLabel(f.label)[1], reach = n ? `, ${pct(m.at_least)} reach n ≥ ${n}` : "";
    lines.push(`  Mathlib: percentile ${m.percentile} of ${number(m.levelled)} statements; ${pct(m.label_share)} ` +
      `are ${f.label}${reach} (${a.rarity}).`);
  }
  const ar = a.area;
  if (ar?.levelled) lines.push(`  ${ar.area}: percentile ${ar.percentile}; ${pct(ar.label_share)} are ${f.label}.`);
  lines.push(`  Refute: ${a.refutation.refute}`, `  Prove: ${a.refutation.prove}`);
  for (const note of a.notes) lines.push("  " + note);
  return lines;
}

export function decodeForms(data) {
  const out = new Map();
  if (!data?.names) return out;
  let prev = "";
  for (const line of data.names.split("\n")) {
    const parts = line.split("\t");
    const name = prev.slice(0, Number(parts[0])) + parts.slice(3).join("\t");
    const code = data.codes[Number(parts[1])];
    const form = code.length === 1 ? { label: code[0], source: code[0] === "-" ? "none" : "error" } :
      { label: code[0], hidden: code[1], quantifiers: code[2], mixed: Boolean(code[3]), q_fun: code[4], fun_label: code[5] };
    out.set(name, [form, data.areas[Number(parts[2])]]);
    prev = name;
  }
  return out;
}

const chainKeys = ["label", "hidden", "quantifiers", "mixed", "q_fun", "fun_label"];

export function placeAudit(name, doc, forms) {
  const mathlib = doc.mathlib;
  if (forms.has(name)) {
    const [form, area] = forms.get(name);
    return audit(form, mathlib.whole, area, mathlib.areas[area] ?? null);
  }
  const c = (doc.rh?.chain ?? []).find(row => row.name === name && !row.missing);
  if (!c) return null;
  const form = Object.fromEntries(chainKeys.filter(k => k in c).map(k => [k, c[k]]));
  if (["-", "?"].includes(form.label)) return audit(form, null);
  return audit(form, mathlib.whole, "RH project, own places", doc.rh.sides.own);
}

export function levelAudit(label, doc) {
  return audit({ label, hidden: 0, quantifiers: 0, mixed: false, q_fun: 0, fun_label: "0" }, doc.mathlib.whole);
}

export function classShares(dist) {
  const cls = pairs(dist.classes);
  const total = [...cls.values()].reduce((a, b) => a + b, 0);
  return Object.fromEntries(CLASSES.map(k => [k, total ? round((cls.get(k) ?? 0) / total, 6) : null]));
}

export function rhLines(doc) {
  const rh = doc?.rh;
  if (!rh) return ["The RH statement audit is not in this copy (rank/statement-audit.json)."];
  const c = rh.comparison;
  const row = (title, key) => `  ${title}: ` + CLASSES.map(k => `${k} ${pct(c[key][k])}`).join(", ");
  const own = rh.sides.own;
  const lines = [`The Riemann hypothesis formalisation: ${number(rh.whole.levelled)} statements with a level; ` +
    `${number(own.levelled)} in the project's own modules.`,
  row("Mathlib", "mathlib"), row("RH, own modules", "rh_own"), row("RH, its Mathlib places", "rh_mathlib"),
  `  Total variation from Mathlib: own modules ${c.tvd_own}, its Mathlib places ${c.tvd_mathlib}.`,
  `  Own modules: ${pct(own.share_higher)} quantify over functions or sets (Mathlib ${pct(doc.mathlib.whole.share_higher)}), ` +
    `mean hidden leaves ${own.mean_hidden} (Mathlib ${doc.mathlib.whole.mean_hidden}).`,
  `  Longest chain: ${number(rh.chain.length)} places; ` + CLASSES.map(k => `${k} ${pairs(rh.chain_distribution.classes).get(k) ?? 0}`).join(", ") + "."];
  for (const p of rh.predictions ?? []) lines.push(`  ${p.id} ${p.pass ? "pass" : "FAIL"}: ${p.rule}.`);
  lines.push("  Pre-registered before measuring; counts only, the formalisation has no licence.");
  return lines;
}

export async function loadAudit(fetcher = globalThis.fetch) {
  if (!loading) {
    const read = path => fetcher(new URL(path, repository)).then(r => (r.ok ? r.json() : null)).catch(() => null);
    loading = Promise.all([read(sources.audit), read(sources.forms)]).then(([doc, forms]) =>
      doc?.format === "mathrpg-statement-audit/1" ?
        { doc, forms: forms?.format === "mathrpg-statement-forms/1" ? decodeForms(forms) : new Map() } : null);
  }
  return loading;
}

export function missingText(worldId) {
  if (worldId === "rh") return "This place belongs to the Riemann hypothesis formalisation. Its form is counted in " +
    "the formalisation's distribution, but not published by name: the formalisation has no licence, so only " +
    "the longest chain's places are named.";
  if (worldId === "flt") return "This copy has a logic table for Mathlib only, not for the FLT formalisation's own places.";
  return "This place is not in rank/statement-forms.json, which holds Mathlib's places on the maps.";
}

export function auditLinesFor(query, data, worldId = null) {
  if (!data) return ["The statement audit is not in this copy of the game (rank/statement-audit.json)."];
  const q = String(query ?? "").trim();
  if (!q || q.toLowerCase() === "rh") return rhLines(data.doc);
  const label = normaliseLabel(q);
  if (label) return auditLines(label, levelAudit(label, data.doc)).slice(1, label === "0" ? undefined : -1);
  const a = placeAudit(q, data.doc, data.forms);
  return a ? auditLines(q, a) : [`${q}: ${missingText(worldId)}`];
}

export function auditView(doc, name, data, worldId) {
  const box = doc.createElement("div");
  box.className = "statement-audit";
  const say = (tag, text, className) => {
    const element = doc.createElement(tag);
    element.textContent = text;
    if (className) element.className = className;
    box.append(element);
    return element;
  };
  if (!data) {
    say("p", "The statement audit is not in this copy of the game.", "dim");
    return box;
  }
  const a = placeAudit(name, data.doc, data.forms);
  if (!a) {
    say("p", missingText(worldId), "dim");
  } else {
    const lines = auditLines(name, a);
    say("p", lines[0].slice(name.length + 2));
    for (const line of lines.slice(1)) {
      const text = line.trim();
      if (text.startsWith("Refute: ") || text.startsWith("Prove: ")) {
        const p = say("p", "");
        const b = doc.createElement("b");
        b.textContent = text.startsWith("Refute: ") ? "Refute: " : "Prove: ";
        p.append(b, text.slice(b.textContent.length));
      } else say("p", text, text.startsWith("Mathlib") || /^[\w.]+: percentile/.test(text) ? "" : "dim");
    }
  }
  if (worldId === "rh" && data.doc.rh) {
    const table = doc.createElement("table"), head = table.createTHead().insertRow();
    for (const title of ["", ...CLASSES]) {
      const cell = doc.createElement("th");
      cell.scope = "col";
      cell.textContent = title;
      head.append(cell);
    }
    const c = data.doc.rh.comparison, body = table.createTBody();
    for (const [title, key] of [["Mathlib", "mathlib"], ["RH, own modules", "rh_own"], ["RH, its Mathlib", "rh_mathlib"]]) {
      const tr = body.insertRow();
      tr.insertCell().textContent = title;
      for (const k of CLASSES) tr.insertCell().textContent = pct(c[key][k]);
    }
    box.append(table);
  }
  say("p", "Read from the statement as Lean writes it; nothing is unfolded, so this is the form as written, not the " +
    "least level of the mathematics.", "dim");
  return box;
}

export function attachAudit(box, name, worldId, fetcher = globalThis.fetch) {
  const details = box.querySelector(".audit-card");
  if (!details) return;
  details.addEventListener("toggle", async () => {
    if (!details.open || details.dataset.done) return;
    details.dataset.done = "1";
    const data = await loadAudit(fetcher);
    details.append(auditView(document, name, data, worldId));
  });
}
