import { readFile } from "node:fs/promises";
import { gunzipSync } from "node:zlib";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "..");
const load = rel => import(pathToFileURL(path.join(root, rel)).href);
const engine = await load("web/play/aphorism/engine.js");
const toml = await load("web/play/aphorism/toml.js");
const packs = await load("web/play/aphorism/pack.js");
const search = await load("web/play/aphorism/search.js");

const input = JSON.parse(await readFile(process.argv[2], "utf8"));
const out = { toml: {}, toy: [], mathlib: [], search: [] };

for (const job of input.search ?? []) {
  const gen = job.mode === "mutations" ? search.mutations(job.spec, job.start, job.options) : search.exhaustive(job.spec, job.options);
  let last = null;
  for (const step of gen) last = step;
  out.search.push(last.found ? { found: last.found.model, places: last.found.places, edges: last.found.edges, tries: last.tries, covered: last.covered ?? null }
    : { found: null, tries: last.tries, covered: last.covered ?? null });
}

for (const [name, text] of Object.entries(input.toml ?? {})) {
  try { out.toml[name] = toml.parse(text); } catch (e) { out.toml[name] = { error: e.message }; }
}

const runOne = (spec, model) => {
  try {
    const r = engine.run(spec, model);
    delete r.seconds;
    return r;
  } catch (e) {
    return { error: e.message };
  }
};

for (const spec of input.toy ?? []) {
  let model;
  try { model = engine.toyModel(spec.model, spec.model.name ?? "inline toy model"); }
  catch (e) { out.toy.push({ error: e.message }); continue; }
  out.toy.push(runOne(spec, model));
}

if ((input.mathlib ?? []).length) {
  const dir = path.join(root, "rank", "aphorism-web");
  const model = await packs.loadPack({
    json: async name => JSON.parse(await readFile(path.join(dir, name), "utf8")),
    bytes: async name => new Uint8Array(gunzipSync(await readFile(path.join(dir, name)))),
  });
  for (const spec of input.mathlib) out.mathlib.push(runOne(spec, model));
}

process.stdout.write(JSON.stringify(out));
