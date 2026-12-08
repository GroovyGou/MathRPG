import assert from "node:assert/strict";
import { readFile, access } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "..");
const load = rel => import(pathToFileURL(path.join(root, rel)).href);
const lab = await load("web/play/lab.js");
const stories = await load("web/play/stories.js");
const engine = await load("web/play/aphorism/engine.js");
const toml = await load("web/play/aphorism/toml.js");
const frames = await load("web/play/aphorism/frames.js");
const graph = await load("web/play/aphorism/graph.js");
const proofs = await load("web/play/aphorism/proofs.js");
let checks = 0;
const ok = () => { checks++; };

const examples = path.join(root, "aphorisms", "examples");
const specs = [];
for (const [file] of lab.EXAMPLES) {
  await access(path.join(examples, file));
  specs.push(toml.parse(await readFile(path.join(examples, file), "utf8")));
}
specs.push(...lab.STORIES.map(([, spec]) => spec));
for (const spec of specs) {
  const { model, ...rest } = spec;
  const back = lab.specFromFields(lab.fieldsFromSpec(rest));
  assert.deepEqual(engine.validate(back), engine.validate(rest), spec.text);
  assert.deepEqual(lab.specFromFields(lab.fieldsFromSpec(back)), back, spec.text);
  const placed = lab.withModel(back, model);
  assert.equal(Object.keys(placed).indexOf("model") <= 3, true);
  assert.deepEqual(toml.parse(toml.stringify(placed)), JSON.parse(JSON.stringify(placed)));
  ok();
}

const shared = { text: "Ölçü — “derin” ∀ε>0", model: { places: { a: { uses: [] }, b: { uses: ["a"] } } } };
assert.deepEqual(lab.decodeShare(lab.encodeShare(shared)), shared);
assert.match(lab.encodeShare(shared), /^[A-Za-z0-9_-]+$/);
ok();

const toy = toml.parse(await readFile(path.join(examples, "toy-groups.toml"), "utf8"));
const model = engine.toyModel(toy, "toy groups");
const rel = engine.run({ text: "spine", statistic: "share", x: "near_chain", threshold: 0.5, frames: { cut: ["all", 2], tie: ["small", "large"] } }, model);
const reading = lab.readResult(rel);
assert.equal(reading.state, "holds");
assert.match(reading.line, /holds in \d+ of the \d+ worlds/);
assert.equal(lab.contextNoun(rel), "worlds");
const failing = engine.run({ text: "x", statistic: "mean", x: "rank", threshold: 1000 }, model);
assert.equal(lab.readResult(failing).state, "fails");
const interval = engine.run({ text: "x", statistic: "share", x: "near_chain", threshold: 0.5, verdict: "interval" }, model);
assert.ok(["holds", "fails", "undecided", "mixed"].includes(lab.readResult(interval).state));
const whole = engine.run({ text: "x", contexts: "whole", statistic: "mean", x: "uses", threshold: 1 }, model);
assert.equal(lab.contextNoun(whole), "context");
ok();

const tr = engine.run({ text: "deeper", kind: "translations", contexts: "whole", measures: ["rank", "closure", "uses"] }, model);
const m = lab.translationMatrix(tr);
assert.deepEqual(m.names, ["rank", "closure", "uses"]);
m.names.forEach((_, i) => {
  assert.equal(m.cells[i][i], 1);
  m.names.forEach((__, j) => assert.equal(m.cells[i][j], m.cells[j][i]));
});
assert.ok(["agree", "disagree"].includes(lab.readResult(tr).state));
for (const [p, q] of lab.disagreeingPairs(tr.values, "rank", "uses")) {
  const s = Math.sign(tr.values[p].rank - tr.values[q].rank), t = Math.sign(tr.values[p].uses - tr.values[q].uses);
  assert.ok(s && t && s !== t);
}
ok();

const grid = frames.frameCells(rel.per_context, rel.threshold, rel.reference_frame);
const shape = frames.gridShape(grid.frames);
assert.deepEqual(shape.rows, ["cut all", "cut 2"]);
assert.deepEqual(shape.cols, ["tie small", "tie large"]);
assert.equal(frames.gridShape(["a", "b"]), null);
assert.equal(frames.gridShape(["x 1", "x 2", "y 1", "z 2"]), null);
ok();

const data = JSON.parse(await readFile(path.join(root, "rank", "aphorism-lab.json"), "utf8"));
for (const card of stories.CARDS) {
  const g = stories.storyGrid(card, data);
  const ref = g.cells.find(c => c.reference);
  assert.ok(ref, `${card.key} ${card.part ?? ""}: reference frame ${card.ref} missing`);
  const summary = (card.part ? data[card.key].summary[card.part] : data[card.key].summary).at;
  assert.equal(ref.counted, summary.contexts, `${card.key} ${card.part ?? ""}`);
  assert.ok(Math.abs(ref.share - summary.universality) < 1e-3, `${card.key} ${card.part ?? ""}: ${ref.share} vs ${summary.universality}`);
  ok();
}

const added = graph.addPlace(toy, "extra");
assert.deepEqual(added.places.extra, { uses: [] });
assert.equal(toy.places.extra, undefined);
const linked = graph.toggleUse(added, "extra", "Set");
assert.deepEqual(linked.places.extra.uses, ["Set"]);
assert.deepEqual(graph.toggleUse(linked, "extra", "Set").places.extra.uses, []);
const removed = graph.removePlace(linked, "Set");
assert.equal(removed.places.Set, undefined);
for (const place of Object.values(removed.places)) assert.ok(!(Array.isArray(place) ? place : place.uses ?? []).includes("Set"));
engine.toyModel(removed, "removed");
const g2 = graph.layout(engine.toyModel(toy, "t"));
assert.equal(g2.nodes.length, Object.keys(toy.places).length);
for (const { from, to } of g2.edges) assert.ok(g2.nodes[from].y < g2.nodes[to].y);
ok();

const one = JSON.parse(await readFile(path.join(root, "lab", "results", "one-plus-one.json"), "utf8"));
const ps = proofs.proofSummary(one);
assert.equal(ps.best.closer, "simp");
assert.equal(ps.best.k, 1);
assert.equal(ps.chain.at(-1).statement, one.theorem);
assert.equal(ps.rows.length, one.summary.length);
assert.match(ps.line, /1 of the 5 checkpoints is enough/);
const form = proofs.proofSpecFromForm({ id: "My-Proof", theorem: "(1 : ℕ) + 1 = 2", budgets: "500, 200000", closers: ["simp"],
  checkpoints: "(1 : ℕ) = Nat.succ 0 | One is the successor of zero.\n\n(1 : ℕ) + 1 = 2" });
assert.deepEqual(form, { id: "my-proof", theorem: "(1 : ℕ) + 1 = 2", budgets: [500, 200000], closers: ["simp"],
  checkpoints: [{ statement: "(1 : ℕ) = Nat.succ 0", sentence: "One is the successor of zero." }, { statement: "(1 : ℕ) + 1 = 2" }] });
for (const bad of [{ id: "x y" }, { theorem: "" }, { closers: [] }, { closers: ["simp", "aesop", "omega", "decide"] },
  { closers: ["rfl"] }, { budgets: "0" }, { budgets: "500, 500" }, { budgets: "1, 2, 3" }, { budgets: "500000" },
  { checkpoints: Array.from({ length: 12 }, (_, i) => `(${i} : ℕ) = ${i}`).join("\n") }]) {
  assert.throws(() => proofs.proofSpecFromForm({ id: "a", theorem: "True", budgets: "500", closers: ["simp"], checkpoints: "", ...bad }), proofs.ProofFormError);
}
ok();

console.log(JSON.stringify({ closers: proofs.PROOF_CLOSERS, limits: proofs.PROOF_LIMITS }));
console.log(`Aphorism lab screen helpers passed (${checks} checks).`);
