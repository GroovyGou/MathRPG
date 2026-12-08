import { Model } from "./engine.js";

export const PACK_FORMAT = "mathrpg-aphorism-web/1";
export const PACK_COMMAND = "py -3 -I world/aphorism_pack.py";

export async function gunzipBrowser(response) {
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function decodeEdges(bytes, n) {
  const start = new Uint32Array(n + 1);
  let total = 0, p = 0;
  const read = () => {
    let v = 0, shift = 0, b;
    do {
      b = bytes[p++];
      v += (b & 127) * 2 ** shift;
      shift += 7;
    } while (b & 128);
    return v;
  };
  const counts = new Uint32Array(n);
  const save = p;
  for (let i = 0; i < n; i++) {
    const c = read();
    counts[i] = c;
    for (let k = 0; k < c; k++) read();
    total += c;
  }
  p = save;
  const targets = new Int32Array(total);
  let at = 0;
  for (let i = 0; i < n; i++) {
    const c = read();
    start[i] = at;
    let prev = 0;
    for (let k = 0; k < c; k++) {
      prev += read();
      targets[at++] = prev;
    }
  }
  start[n] = at;
  return { start, targets };
}

export async function loadPack({ json, bytes }) {
  const meta = await json("meta.json");
  if (meta.format !== PACK_FORMAT) throw new Error(`the aphorism pack has format ${meta.format}, expected ${PACK_FORMAT}: run ${PACK_COMMAND}`);
  const [names, ranks, edges, folders, axioms, logic] = await Promise.all([
    bytes("names.txt.gz"), bytes("ranks.i32.gz"), bytes("edges.varint.gz"),
    bytes("folders.u16.gz"), bytes("axioms.u8.gz"), bytes("logic.u8x4.gz")]);
  const nameList = new TextDecoder().decode(names).split("\n");
  const n = meta.places;
  if (nameList.length !== n) throw new Error("the aphorism pack is damaged (names): run " + PACK_COMMAND);
  const rank = new Int32Array(ranks.buffer.slice(ranks.byteOffset, ranks.byteOffset + 4 * n));
  const { start, targets } = decodeEdges(edges, n);
  const folderIds = new Uint16Array(folders.buffer.slice(folders.byteOffset, folders.byteOffset + 2 * n));
  const table = meta.folders;
  const model = new Model({
    label: "mathlib",
    kind: "mathlib",
    names: nameList,
    down: i => targets.subarray(start[i], start[i + 1]),
    rank,
    worlds: new Map(Object.entries(meta.worlds)),
    axbits: meta.has_axioms ? axioms : null,
    folders: i => (folderIds[i] ? table[folderIds[i] - 1] : null),
    logic: meta.has_logic ? (i => (logic[4 * i] === 255 ? null : [logic[4 * i], logic[4 * i + 1], logic[4 * i + 2], logic[4 * i + 3]])) : null,
  });
  model.notes.push(...(meta.notes ?? []));
  model.meta = meta;
  return model;
}
