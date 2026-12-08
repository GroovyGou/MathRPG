import { SpecError, run, toyModel } from "./engine.js";
import { PACK_COMMAND, gunzipBrowser, loadPack } from "./pack.js";
import { exhaustive, mutations } from "./search.js";

const PACK = new URL("../../../rank/aphorism-web/", import.meta.url);
let pack = null;

async function fetchOk(name) {
  const response = await fetch(new URL(name, PACK));
  if (!response.ok) throw new Error(`The Mathlib pack is missing (${name}: ${response.status}). Build it once with: ${PACK_COMMAND}`);
  return response;
}

function mathlib() {
  pack ??= loadPack({
    json: async name => (await fetchOk(name)).json(),
    bytes: async name => gunzipBrowser(await fetchOk(name)),
  }).catch(error => { pack = null; throw error; });
  return pack;
}

function modelFor(toy) {
  if (toy) return toyModel(toy, toy.name ?? "toy model");
  return null;
}

const send = (id, type, data = {}) => postMessage({ id, type, ...data });

async function handle({ id, type, spec, toy, mode, start, options }) {
  if (type === "pack") {
    const model = await mathlib();
    return send(id, "pack", { places: model.names.length, worlds: [...model.worlds.keys()], notes: model.notes,
      hasAxioms: Boolean(model.axbits), hasFolders: Boolean(model.folders), hasLogic: Boolean(model.logic) });
  }
  if (type === "run") {
    const model = modelFor(toy) ?? await mathlib();
    let last = 0;
    const result = run(spec, model, {
      log: ({ done, of }) => {
        const now = Date.now();
        if (now - last > 150 || done === of) { last = now; send(id, "progress", { done, of }); }
      },
    });
    return send(id, "result", { result });
  }
  if (type === "search") {
    const steps = mode === "mutations" ? mutations(spec, start, options) : exhaustive(spec, options);
    let last = 0;
    for (const step of steps) {
      if (step.type === "end") return send(id, "result", { search: step });
      const now = Date.now();
      if (step.type === "better" || now - last > 200) { last = now; send(id, "progress", step); }
    }
  }
  throw new Error(`unknown job ${type}`);
}

onmessage = async event => {
  const { id } = event.data;
  try {
    await handle(event.data);
  } catch (error) {
    send(id, "error", { message: error.message, spec: error instanceof SpecError });
  }
};
