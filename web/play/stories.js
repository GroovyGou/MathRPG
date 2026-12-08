// Stories and frames (28.11): the aphorism cards. Each card is a short story about mathematics that the game measured
// (world/aphorism_lab.py, rank/aphorism-lab.json): does its verdict survive a change of frame (a rotation of the map,
// a cone's cut, a tie-break, a threshold), and where does it hold? Under every card: "Invariant: …" or "Frame: …",
// and the two numbers. The words below are this file's; every number comes from the JSON. Vocabulary
// (docs/how-the-game-works.md, "Six kinds of statement"): a translation is one measurable version of a claim.
import { el } from "./quest.js";
import { frameCells, frameGridElement } from "./aphorism/frames.js";

export const LAB = new URL("../../rank/aphorism-lab.json", import.meta.url);

const percent = value => value == null ? "–" : `${Math.round(value * 100)}%`;
const fixed = value => value == null ? "–" : value.toFixed(2);

// What each card claims, what was varied, and how to read its result; `numbers` picks the measured values.
export const CARDS = [
  {
    key: "A1", part: "plane", title: "Near on the map means similar foundations", ref: "rotate 0",
    perContext: d => ({ atlas: Object.fromEntries(Object.entries(d.A1.frames).map(([f, v]) => [f, v.plane])) }),
    frames: "24 rotations and reflections of the atlas plane, distance read in the plane",
    numbers: d => `ρ = ${fixed(d.A1.frames["rotate 0"].plane)} between map distance and shared foundations (Jaccard), ` +
      `over ${d.A1.pairs.toLocaleString("en")} pairs of ${d.A1.worlds} worlds`,
  },
  {
    key: "A1", part: "left-right", title: "Further left means different foundations", ref: "rotate 0",
    perContext: d => ({ atlas: Object.fromEntries(Object.entries(d.A1.frames).map(([f, v]) => [f, v["left-right"]])) }),
    frames: "the same 24 frames, distance read on the left-right axis only",
    numbers: d => {
      const values = Object.values(d.A1.frames).map(frame => frame["left-right"]);
      const holds = values.filter(value => value >= d.aphorisms.A1.threshold).length;
      return `ρ from ${fixed(Math.min(...values))} to ${fixed(Math.max(...values))}; it holds in ${holds} of ${values.length} frames`;
    },
  },
  {
    key: "A2", title: "Deeper results stand on more", ref: "mathlib", perContext: d => ({ "all worlds": d.A2.rho }),
    frames: "rank counted inside cones cut at 2, 3, 4, 6 and 8 steps, and in all of Mathlib",
    numbers: d => `ρ between rank and foundations: ${Object.values(d.A2.rho).map(fixed).join(", ")} ` +
      `(${d.A2.worlds} worlds; deeper cuts, higher ρ)`,
  },
  {
    key: "A3", title: "The longest chain is the spine of the proof", ref: "small r=1", perContext: d => d.A3.worlds,
    frames: "five tie-breaks between equally long chains; one or two steps around the chain",
    numbers: d => {
      const shares = Object.values(d.A3.worlds).map(world => world["small r=1"]).sort((a, b) => a - b);
      return `median share of a world's foundations on or next to the chain: ${percent(shares[shares.length >> 1])}`;
    },
  },
  {
    key: "A4", title: "Height on the map is the rank", ref: "game map", perContext: d => d.A4.worlds,
    frames: "the world's own map and cones cut at 2, 3, 4, 6 and 8 steps",
    numbers: d => {
      const values = Object.values(d.A4.worlds).map(world => world["game map"]).filter(v => v != null).sort((a, b) => a - b);
      return `ρ between height on the map and rank in Mathlib: median ${fixed(values[values.length >> 1])}, ` +
        `lowest ${fixed(values[0])}`;
    },
  },
  {
    key: "A5", part: "worlds", title: "Platonist in theory, intuitionist in practice", ref: "choice, all places",
    perContext: d => d.A5.worlds,
    frames: "which axioms count as non-constructive (Classical.choice; with propext; all three standard axioms), " +
      "all places or theorems only",
    numbers: d => `median share of a world's foundations free of Classical.choice: ` +
      `${percent(d.A5.median_world_share["choice, all places"])}; free of all three axioms: ` +
      `${percent(d.A5.median_world_share["all three, all places"])}. In all of Mathlib: ` +
      `${percent(d.A5.mathlib["choice, all places"])} and ${percent(d.A5.mathlib["all three, all places"])}`,
  },
  {
    key: "A6", part: "all pairs", title: "Same name, same idea", ref: "suffix tol=2 seed=1",
    perContext: d => ({ "all pairs": Object.fromEntries(Object.entries(d.A6.frames).map(([f, v]) => [f, v.all])) }),
    frames: "three ways to cut a name to its stem, ranks matched exactly or within 2 or 5, three random draws",
    numbers: d => {
      const ref = d.A6.frames["suffix tol=2 seed=1"], meet = d.A6.meet;
      const pair = d.A6.pairs.find(p => [p.a, p.b].includes("Continuous") && [p.a, p.b].includes("Cardinal.continuum"));
      const example = pair ? ` ${pair.a} and ${pair.b} share ${pair.jaccard_distance === 1 ? "no" : "some"} ` +
        `foundations${pair.meet ? `; they first meet in ${pair.meet} (rank ${pair.meet_rank})` : ""}.` : "";
      return `${ref.pairs} pairs of places named alike in different areas: a pair is nearer than random pairs of ` +
        `similar rank in ${percent(ref.all)} of cases, but only just (mean distance ${fixed(ref.mean_d)} against ` +
        `${fixed(ref.mean_baseline)}). ${meet.found} of ${meet.pairs} pairs meet in a place that stands on both; ` +
        `random pairs ${meet.baseline_found} of ${meet.baseline_pairs}.${example}`;
    },
  },
  {
    key: "A6", part: "per word", contexts: "words", title: "Each shared name is a shared idea", ref: "suffix tol=2 seed=1",
    perContext: d => d.A6.per_word,
    frames: "the same 27 frames, read word by word",
    numbers: d => {
      const per = Object.entries(d.A6.per_word).map(([word, frames]) => [word, frames["suffix tol=2 seed=1"]])
        .filter(([, v]) => v != null);
      const holds = per.filter(([, v]) => v >= d.aphorisms.A6.threshold).length;
      return `${holds} of ${per.length} words are nearer than random in the game's frame`;
    },
  },
  {
    key: "A7", title: "The route you find is the depth", ref: "first name", perContext: d => d.A7.worlds,
    frames: "six ways to choose the next step down: first or last name, fewest foundations, three random draws",
    numbers: d => {
      const ratios = Object.values(d.A7.median_ratio);
      return `a route found down is a median ${percent(d.A7.median_ratio["first name"])} as long as the rank ` +
        `(from ${percent(Math.min(...ratios))} to ${percent(Math.max(...ratios))} over the six ways); ` +
        "the longest chain, which the rank counts, is a different route";
    },
  },
];

// "Invariant" when the verdict is the same in every frame of every context; "Frame" otherwise. A story can be
// invariantly false: the second sentence says whether it holds in the frame the game uses. A context is one world, or
// the whole atlas for a story about the atlas.
export function cardReading(summary, contexts = "worlds") {
  const at = summary.at, single = at.contexts === 1;
  const kind = at.invariance === 1 ? "Invariant" : "Frame";
  const survives = single ? (kind === "Invariant" ? "its verdict is the same in every frame tried"
    : "its verdict changes with the frame")
    : kind === "Invariant" ? `in each of the ${at.contexts} ${contexts}, its verdict is the same in every frame tried`
      : `its verdict survives every frame in ${percent(at.invariance)} of the ${at.contexts} ${contexts}`;
  const holds = single ? (at.universality === 1 ? "it holds" : "it does not hold")
    : `it holds in ${Math.round(at.universality * at.contexts)} of the ${at.contexts} ${contexts}`;
  return { kind, line: `${kind}: ${survives}. In the frame the game uses, ${holds}.`,
    band: `With the threshold moved by ± 0.1, the verdict is frame-proof in ${percent(summary.minus.invariance)} and ` +
      `${percent(summary.plus.invariance)} of ${single ? "the cases" : `the ${contexts}`}: a threshold is a frame too.` };
}

// The authors' own slogans (Mathlib docstrings), against what the dependency data says.
export function authorLine(entry) {
  const verdict = entry.measurable === "no" ? "Not measurable on this data" : entry.agrees === true ? "Agrees"
    : entry.agrees === false ? "Disagrees" : "Not measured";
  const detail = entry.measurable === "no" ? entry.why : entry.measured;
  return { verdict, text: `“${entry.quote}” (${entry.source}). ${verdict}: ${detail}.` +
    (entry.note ? ` Note: ${entry.note}.` : "") };
}

export function nearText(c) {
  return `Three translations of "near" for two places named alike: shared foundations, how far up they first meet, and ` +
    `how far apart their files are. They hardly agree (ρ ${Object.values(c.spearman).map(fixed).join(", ")}): two ` +
    `of them give opposite answers for ${percent(c.disagreeing_share)} of the ${c.pairs.toLocaleString("en")} ` +
    `pairs of pairs, with ${c.majority_3_cycles.toLocaleString("en")} majority cycles.`;
}

export function foundText(c) {
  return `Add a fourth translation of "deeper", the length of a route found down, and two translations give opposite ` +
    `answers for ${percent(c.disagreeing_share)} of the pairs of worlds, with ` +
    `${c.majority_3_cycles.toLocaleString("en")} majority cycles.`;
}

export function contradictionText(c) {
  return `Three translations of "deeper": rank in Mathlib, number of foundations, and height on the world's own map. They ` +
    `agree closely (ρ ${Object.values(c.spearman).map(fixed).join(", ")}), yet two of them give opposite answers ` +
    `for ${percent(c.disagreeing_share)} of the ${c.pairs.toLocaleString("en")} pairs of worlds. Each translation ` +
    "orders the worlds on its own; merged by majority, " +
    `${c.majority_3_cycles.toLocaleString("en")} triples of worlds have no order that agrees with the majority.`;
}

// Memes, measured (28.11): jokes about mathematics in our own words (world/meme_lab.py, rank/meme-lab.json). Every card
// shows its label and its number; a meme is never shown bare.
export const MEME_LAB = new URL("../../rank/meme-lab.json", import.meta.url);

const count = value => value.toLocaleString("en");
const shares = (m, names) => names.map(([text, frame]) => `${text} ${percent(m.frames[frame])}`).join(", ");
const inWorlds = (m, frame) => `Inside the foundations of a single world's result the median is ` +
  `${percent(m.worlds_median[frame])}.`;

const MEME_NUMBERS = {
  M1: m => `${percent(m.frames["choice, all places"])} of Mathlib's places rest on Classical.choice ` +
    `(theorems only: ${percent(m.frames["choice, theorems"])}). Count propext as well and it is ` +
    `${percent(m.frames["choice or propext, all places"])}; all three standard axioms, ` +
    `${percent(m.frames["any of the three, all places"])}. ${inWorlds(m, "choice, all places")}`,
  M2: m => `${percent(m.frames["primary statement, all places"])} of Mathlib's places stand on Zorn's lemma ` +
    `(on any zorn lemma: ${percent(m.frames["any zorn lemma, all places"])}). ` +
    inWorlds(m, "primary statement, all places"),
  M3: m => `Places standing on a ring class: ${shares(m, [["Ring", "Ring, all places"],
    ["Semiring", "Semiring, all places"], ["CommRing", "CommRing, all places"]])}. ` + inWorlds(m, "Ring, all places"),
  M4: m => `${percent(m.frames["Set, all places"])} of Mathlib's places stand on Set (with Finset: ` +
    `${percent(m.frames["Set or Finset, all places"])}). ${inWorlds(m, "Set, all places")} Note: ${m.note}.`,
  M5: m => {
    const p = m.proof_sizes?.[m.place], nat = m.proof_sizes?.[m.nat];
    const depth = `Dependency depth: rank ${m.rank} (a typical place: ${m.median_rank}; the deepest: ` +
      `${m.highest_rank}); only ${percent(m.frames["depth, all places"])} of places are shallower, and it stands on ` +
      `${count(m.closure)} places (2 + 2 = 4: rank ${m.compare.rank}, ${count(m.compare.closure)} places).`;
    if (!p) return `${depth} Note: ${m.note}.`;
    return `Source: ${p.source_lines} lines (${m.tactic_lines} tactic lines) in ${p.file}. ${depth} The proof term ` +
      `Lean builds: ${count(p.term_tree_nodes)} nodes as a tree, ${count(p.term_dag_nodes)} distinct. Everything it ` +
      `uses down to Lean's core, plumbing included: ${count(p.transitive_constants)} constants, ` +
      `${count(p.transitive_dag_nodes)} distinct subterms. Mathlib states it for any AddMonoidWithOne R; for ℕ alone ` +
      `rfl needs ${count(nat.transitive_constants)} constants. Note: ${m.note}.`;
  },
  M6: m => {
    const gt = m.places["Real.pi_gt_three"], lt = m.places["Real.pi_lt_d2"];
    return `Real.pi_gt_three (π > 3) is a place of rank ${gt.rank} standing on ${count(gt.closure)} places. ` +
      (m.loose_holds && lt ? `With Real.pi_lt_d2 (π < 3.15, rank ${lt.rank}) the loose translation survives: π is 3 ` +
        "to one digit." : "");
  },
  M7: m => `No number: ${m.why}.`,
};

const MEME_LINES = {
  "invariant": "Invariant: the literal claim holds in every frame tried.",
  "frame": "Frame: the literal claim holds in some frames and fails in others.",
  "exaggerated but the direction is right": "Exaggerated, but the direction is right: “everything” fails in every " +
    "frame tried, “most” holds.",
  "refuted": "Refuted: the claim fails in every frame tried.",
  "not measurable": "Not measurable on this data.",
  "depends on the translation": "Depends on the translation: its translations get different verdicts, so the claim is " +
    "vague rather than true or false.",
};

// One translation of a claim and its label ("source length: refuted").
const translationLine = r => `${r.id}: ${r.label}`;

// One meme card: its label line, its number, the frames tried and the threshold band (none for an equation).
export function memeCard(m, worlds) {
  const frames = m.frames ? Object.keys(m.frames).join("; ") + (m.worlds_median ?
    `; and the foundations of each of the ${worlds} worlds` : "") : null;
  const s = m.summary?.Mathlib;
  const words = m.kind === "depth" ? `In the depth translation, “hundreds of pages” means deeper than ${percent(m.thresholds.literal)} of ` +
    `the places, “deep” deeper than ${percent(m.thresholds.direction)}.` : `“Everything” means at least ` +
    `${percent(m.thresholds.literal)}, “most” at least ${percent(m.thresholds.direction)}.`;
  const band = s && m.kind !== "equation" ? `${words} With the threshold moved by ± 0.1 the verdict is ` +
    `frame-proof in ${percent(s.minus.invariance)} and ${percent(s.plus.invariance)} of the cases.` : null;
  const kind = m.label === "invariant" ? "invariant" : m.label === "frame" ? "frame" : "";
  return { title: `“${m.text}”`, kind, line: MEME_LINES[m.label], numbers: MEME_NUMBERS[m.id]?.(m) ?? "–",
    frames: frames && `Frames tried: ${frames}.`, band, translations: (m.translations ?? []).join("; "),
    verdicts: m.readings ? `Verdict per translation: ${m.readings.map(translationLine).join("; ")}. The translations ` +
      `${m.readings_agree ? "agree" : "disagree"}.` : null };
}

// Harder claims (28.11): relational, comparative and conditional, each with two or three translations
// (rank/meme-lab.json "harder"). A claim whose translations get different labels "depends on the translation".
const translation = (h, id) => h.translations.find(t => t.id === id);
const at = (h, id, frame) => translation(h, id).frames[frame ?? translation(h, id).reference];

const areasOnReal = h => {
  const values = Object.values(translation(h, "deepest of its area").per_area_deepest_5pct_theorems).filter(v => v != null);
  return `${values.filter(v => v >= h.thresholds.literal).length} of the ${values.length}`;
};

const HARD_NUMBERS = {
  H1: h => `${percent(at(h, "real numbers"))} of the ${count(h.places)} number theory places stand on Real ` +
    `(on Complex: ${percent(at(h, "real numbers", "Complex, all places"))}); ` +
    `${percent(at(h, "analysis proper"))} on a place of Mathlib.Analysis, ` +
    `${percent(at(h, "analysis proper", "Complex.exp, all places"))} on Complex.exp.`,
  H2: h => {
    const m = translation(h, "medians"), f = "closure seed 1, by module, all places";
    return `A random analysis place has a higher rank than a random algebra place ${percent(at(h, "chance"))} of ` +
      `the time, more foundations ${percent(at(h, "chance", f))}. The median analysis place has rank ` +
      `${m.medians[m.reference][0]} against ${m.medians[m.reference][1]} (${m.ratios[m.reference]}×) and stands on ` +
      `${count(m.medians[f][0])} places against ${count(m.medians[f][1])} (${m.ratios[f]}×). With the broad areas ` +
      `(${h.sides.broad.join(" against ")}): ${percent(at(h, "chance", "rank, broad, all places"))}.`;
  },
  H3: h => `Of Mathlib's deepest 5% of theorems, ${percent(at(h, "deepest of Mathlib"))} stand on Real (deepest 1%: ` +
    `${percent(at(h, "deepest of Mathlib", "deepest 1%, theorems"))}, 10%: ` +
    `${percent(at(h, "deepest of Mathlib", "deepest 10%, theorems"))}). Of the deepest 5% of each area's theorems, ` +
    `only ${percent(at(h, "deepest of its area"))}; in ${areasOnReal(h)} areas the deepest stand on it almost always (90% or more), ` +
    `in the others less often. Real has rank ${h.real_rank}; ${percent(h.all_places_on_real)} of all places stand on it.`,
  H4: h => `A famous theorem (one of ${h.tops} catalogue world tops) has a higher rank than an ordinary place of the ` +
    `same kind and area in ${percent(at(h, "rank"))} of cases (same kind only: ` +
    `${percent(at(h, "rank", "same kind, whole pool"))}) and more foundations in ${percent(at(h, "foundations"))}. ` +
    `Median rank ${h.median_rank_tops}, against ${h.median_rank_theorems} for all theorems.`,
  H5: h => `${percent(at(h, "places"))} of Mathlib's places stand on TopologicalSpace (theorems: ` +
    `${percent(at(h, "places", "TopologicalSpace, theorems"))}), but ${percent(at(h, "famous results"))} of the ` +
    `catalogue world tops do. Inside one world's foundations the median share is ` +
    `${percent(translation(h, "places").inside_worlds_median["TopologicalSpace, all places"])}.`,
  H6: h => {
    const lot = translation(h, "if used, a lot");
    return `${percent(at(h, "places"))} of the places outside category theory never stand on ` +
      `CategoryTheory.Category (outside its areas too: ` +
      `${percent(at(h, "places", "Category, outside its areas, all places"))}); ${percent(at(h, "famous results"))} ` +
      `of the famous results outside it are free of it. Of the ${count(lot.users)} places outside that do use it, ` +
      `${percent(at(h, "if used, a lot"))} stand on at least 100 category theory places (median ` +
      `${count(lot.median_ct_places)}, ${lot.sampled} sampled). Note: ${h.note}.`;
  },
  H7: h => `${percent(at(h, "strict conditional"))} of the ${count(h.on_choice)} theorems resting on ` +
    `Classical.choice are deeper than the median theorem (rank ${h.cuts["deeper than the median"]}); ` +
    `${percent(at(h, "strict conditional", "choice, among the deepest quarter"))} are in the deepest quarter. Yet a ` +
    `theorem on choice is deeper than one without ${percent(at(h, "tendency"))} of the time, and the converse ` +
    `holds: ${percent(h.converse["choice, deeper than the median"])} of the theorems deeper than the median rest on ` +
    "choice.",
};

// One harder card: label line, numbers, each translation with its own verdict, and whether they agree.
export function harderCard(h) {
  const s = h.summary.Mathlib, names = Object.keys(h.frames);
  const kind = h.label === "invariant" ? "invariant" : h.label === "frame" ? "frame" : "";
  return { title: `“${h.text}”`, kind, line: MEME_LINES[h.label], numbers: HARD_NUMBERS[h.id]?.(h) ?? "–",
    translations: h.translations.map(t => `${t.text} → ${t.label}`),
    agree: h.translations_agree ? "The translations agree: a clear claim." :
      "The translations disagree: the claim is vague, and its verdict depends on the translation.",
    frames: `Frames tried: ${names.length}, for example ${names.slice(0, 2).join("; ")}; ${names.at(-1)}.`,
    band: `“Almost every” means at least ${percent(h.thresholds.literal)}, “most” or “more” at least ` +
      `${percent(h.thresholds.direction)}. With the threshold moved by ± 0.1 the literal verdict is frame-proof in ` +
      `${percent(s.minus.invariance)} and ${percent(s.plus.invariance)} of the cases.` };
}

export function harderClashText(c) {
  return `Which of two areas is deeper? The claims answer it four ways: by median rank and by median foundations ` +
    `(“analysis needs more”), by the share standing on the real numbers (“deep means real”) and by the share resting ` +
    `on choice (“choice means deep”). Over ${c.worlds} areas, two of these translations give opposite answers for ` +
    `${percent(c.disagreeing_share)} of the ${count(c.pairs)} pairs of areas, with ${count(c.majority_3_cycles)} ` +
    `majority cycles (ρ ${Object.values(c.spearman).map(fixed).join(", ")}).`;
}

async function showMemes(root, signal) {
  root.append(el("h3", "Memes, measured"),
    el("p", "Memes are compressed stories about mathematics. Here are a few, measured."));
  let data;
  try {
    const response = await fetch(MEME_LAB, { signal });
    if (!response.ok) throw new Error(`The meme measurements could not be loaded (${response.status}).`);
    data = await response.json();
  } catch (error) {
    if (!signal?.aborted) root.append(el("p", error.message, { role: "status" }));
    return;
  }
  if (signal?.aborted) return;
  const list = root.appendChild(el("div", null, { class: "story-cards" }));
  for (const m of data.memes) {
    const card = memeCard(m, data.worlds);
    const item = list.appendChild(el("article", null, { class: `story-card ${card.kind}`.trim() }));
    item.append(el("h3", card.title), el("p", card.line, { class: "story-kind" }), el("p", card.numbers));
    if (card.translations) item.append(el("p", `Translations: ${card.translations}.`, { class: "dim" }));
    if (card.verdicts) item.append(el("p", card.verdicts, { class: "dim" }));
    if (card.frames) item.append(el("p", card.frames, { class: "dim" }));
    if (card.band) item.append(el("p", card.band, { class: "dim" }));
  }
  if (data.harder?.length) {
    root.append(el("h3", "Harder claims, measured"), el("p", "Claims that compare, relate or say “if … then”. " +
      "Each has two or three translations; a clear claim gets the same verdict under every translation."));
    const hard = root.appendChild(el("div", null, { class: "story-cards" }));
    for (const h of data.harder) {
      const card = harderCard(h);
      const item = hard.appendChild(el("article", null, { class: `story-card ${card.kind}`.trim() }));
      item.append(el("h3", card.title), el("p", card.line, { class: "story-kind" }), el("p", card.numbers));
      const list = item.appendChild(el("ul", null, { class: "dim" }));
      for (const t of card.translations) list.append(el("li", t));
      item.append(el("p", card.agree, { class: "dim" }), el("p", card.frames, { class: "dim" }),
        el("p", card.band, { class: "dim" }));
    }
    if (data.harder_contradiction) root.append(el("p", harderClashText(data.harder_contradiction)));
  }
  root.append(el("p", `Measured on Mathlib's dependency data, ${data.data.rule}.`, { class: "dim" }));
}

export function storyGrid(card, data) {
  return frameCells(card.perContext(data), data.aphorisms[card.key].threshold, card.ref);
}

export async function showStories(root, { signal } = {}) {
  root.append(el("p", "Short stories about mathematics, measured. A frame is a choice we made and could have " +
    "made otherwise: how the map is turned, where a cone is cut, which of two equally long chains is followed. " +
    "A story that survives every frame says something about the mathematics; one that does not is about the picture."));
  const status = root.appendChild(el("p", "Loading the measurements…", { role: "status" }));
  let data;
  try {
    const response = await fetch(LAB, { signal });
    if (!response.ok) throw new Error(`The measurements could not be loaded (${response.status}).`);
    data = await response.json();
  } catch (error) {
    if (!signal?.aborted) status.textContent = error.message;
    return;
  }
  if (signal?.aborted) return;
  status.remove();
  const list = root.appendChild(el("div", null, { class: "story-cards" }));
  for (const card of CARDS) {
    const result = data[card.key];
    const summary = card.part ? result.summary[card.part] : result.summary;
    const verdict = cardReading(summary, card.contexts);
    const item = list.appendChild(el("article", null, { class: `story-card ${verdict.kind.toLowerCase()}` }));
    item.append(el("h3", `“${card.title}.”`), el("p", verdict.line, { class: "story-kind" }),
      el("p", card.numbers(data)), el("p", `Frames tried: ${card.frames}.`, { class: "dim" }));
    const details = item.appendChild(el("details", null, { class: "frame-details" }));
    details.append(el("summary", "Frame grid"));
    details.addEventListener("toggle", () => {
      if (details.open && details.childElementCount === 1) details.append(frameGridElement(storyGrid(card, data), { noun: card.contexts ?? "worlds" }));
    });
    item.append(el("p", verdict.band, { class: "dim" }));
  }
  root.append(el("p", null, { class: "lab-link" }));
  root.lastChild.append("Test a story of your own, or look for a small model where one fails: ", el("a", "open the Aphorism lab", { href: "#/lab" }), ".");
  root.append(el("h3", "When stories meet"), el("p", contradictionText(data.contradiction)));
  if (data.contradiction_deeper_with_found) root.append(el("p", foundText(data.contradiction_deeper_with_found)));
  if (data.contradiction_near) root.append(el("p", nearText(data.contradiction_near)));
  if (data.authors) {
    root.append(el("h3", "In the authors' words"), el("p", "Mathlib's authors write short slogans of their own in " +
      "their files. Where the dependency data can test one, here is what it says."));
    const authors = root.appendChild(el("ul", null, { class: "story-authors" }));
    for (const entry of data.authors) authors.append(el("li", authorLine(entry).text));
  }
  await showMemes(root, signal);
  if (signal?.aborted) return;
  root.append(el("p", "Only the Lean kernel decides what is proved. These cards measure the stories we tell about it.",
      { class: "dim" }));
}
