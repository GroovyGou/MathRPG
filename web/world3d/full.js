// The whole proof of a summit world (world/full_world.py, MR-0072): every place the world's top stands on that the
// summit scene leaves out, as a light layer of points without roads. The viewer adds it only when the player chose
// "Whole proof" in the settings and said Load to the question below; in Summit mode this file is never fetched.
//
// Data: `# mathrpg-full/1<TAB>name<TAB>rank<TAB>x<TAB>z`, then one line per place in the summit scene's coordinates
// (height = rank × scene.ground.height), gzip-compressed. The places are kept in typed arrays and one string of names,
// never as one object per place.

const repository = new URL("../../", import.meta.url);

// Worlds that have a whole-proof file, by world id (the scene id in #/world/<id>). Today only the Riemann hypothesis.
export const FULL_WORLDS = Object.freeze({
  // Three parts, each under the public tree's 5 MB file limit, each starting with the format line; read in order.
  rh: Object.freeze({ files: Object.freeze(["topology/rh-world-full-1.tsv.gz", "topology/rh-world-full-2.tsv.gz",
    "topology/rh-world-full-3.tsv.gz"]), places: 765870, bytes: 11427020 }),
});
export const FULL_FORMAT = "# mathrpg-full/1\tname\trank\tx\tz";
export const WHOLE_PROOF_NOTE = "whole-proof place: roads not loaded";
const MAX_DISTRICTS = 16;   // the point shader's palette: up to 15 named districts and "other namespaces"

export function fullWorldFor(id) {
  return typeof id === "string" && Object.hasOwn(FULL_WORLDS, id) ? FULL_WORLDS[id] : null;
}

// The addresses of a world's whole-proof files, in reading order.
export function fullURL(entry) {
  return entry.files.map(file => new URL(file, repository));
}

const count = new Intl.NumberFormat("en");
export function fullQuestion(entry) {
  return `The whole proof adds ${count.format(entry.places)} places (${(entry.bytes / 1e6).toFixed(1)} MB download). ` +
    "Load it?";
}

// The district palette of a summit scene, from its legend: d0, d1 … are named "<namespace> (<count>)"; every other
// first part of a name is "other namespaces", in the scene's grey.
export function districtPalette(style) {
  const names = [], colours = [];
  for (const [key, colour, label] of style?.legend ?? []) {
    if (names.length >= MAX_DISTRICTS - 1) break;
    if (!/^d\d+$/.test(key) || typeof label !== "string" || typeof colour !== "string") continue;
    names.push(label.replace(/\s*\(\d+\)$/, ""));
    colours.push(colour);
  }
  const index = new Map(names.map((name, i) => [name, i]));
  names.push("other namespaces");
  colours.push(style?.colours?.other ?? "#9C9384");
  return { names, colours, index, other: names.length - 1 };
}

// The places of a whole-proof file. Names live in one string, "\n" before and after each, so an exact or prefix search
// is one indexOf; `ends[i]` is where name i ends in that string.
export class FullPlaces {
  constructor(palette, height = 1, capacity = 1024) {
    this.palette = palette;
    this.height = height;
    this.count = 0;
    this.allocate(Math.max(1, capacity));
    this.parts = [];      // names joined by "\n", one string per parsed chunk
    this.pending = [];    // names of the chunk being parsed
    this.cursor = 1;      // where the next name starts in the joined string
    this.joined = null;
    this.lower = undefined;
  }

  allocate(capacity) {
    const grow = (Type, old, size) => {
      const next = new Type(size);
      if (old) next.set(old.subarray(0, Math.min(old.length, size)));
      return next;
    };
    this.capacity = capacity;
    this.positions = grow(Float32Array, this.positions, 3 * capacity);
    this.ranks = grow(Uint16Array, this.ranks, capacity);
    this.districts = grow(Uint8Array, this.districts, capacity);
    this.ends = grow(Uint32Array, this.ends, capacity);
  }

  push(name, rank, x, z) {
    if (this.count === this.capacity) this.allocate(Math.ceil(this.capacity * 1.5));
    const i = this.count++;
    this.positions[3 * i] = x;
    this.positions[3 * i + 1] = rank * this.height;
    this.positions[3 * i + 2] = z;
    this.ranks[i] = rank;
    const dot = name.indexOf(".");
    const district = this.palette.index.get(dot < 0 ? name : name.slice(0, dot));
    this.districts[i] = district ?? this.palette.other;
    this.cursor += name.length;
    this.ends[i] = this.cursor;
    this.cursor += 1;
    this.pending.push(name);
  }

  flush() {
    if (!this.pending.length) return;
    this.parts.push(this.pending.join("\n"));
    this.pending = [];
    this.lower = undefined;
  }

  text() {
    this.flush();
    if (this.parts.length) {
      // Fold the new pieces into the one string and let them go, so the names are held once.
      this.joined = (this.joined ?? "\n") + this.parts.join("\n") + "\n";
      this.parts = [];
    }
    return this.joined ?? "\n";
  }

  // The places' names in lower case for search, or null when lower case changes a name's length (then search is
  // case-sensitive, because the offsets would no longer match).
  lowerText() {
    if (this.lower === undefined) {
      const text = this.text(), lower = text.toLowerCase();
      this.lower = lower.length === text.length ? lower : null;
    }
    return this.lower;
  }

  start(i) {
    return i ? this.ends[i - 1] + 1 : 1;
  }

  name(i) {
    return this.text().slice(this.start(i), this.ends[i]);
  }

  district(i) {
    return this.palette.names[this.districts[i]];
  }

  // The place whose name begins at `position` of the joined string.
  indexAt(position) {
    let lo = 0, hi = this.count - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1, start = this.start(mid);
      if (start === position) return mid;
      if (start < position) lo = mid + 1;
      else hi = mid - 1;
    }
    return -1;
  }

  find(name) {
    if (!name || name.includes("\n")) return -1;
    const at = this.text().indexOf("\n" + name + "\n");
    return at < 0 ? -1 : this.indexAt(at + 1);
  }

  // Exact names first, then names that start with the query, highest rank first (the file's order). Case-insensitive
  // like the summit's search; results are small objects for the search list only.
  search(query, limit = 20) {
    const raw = query.trim();
    if (!raw || raw.includes("\n") || limit <= 0) return [];
    const lower = this.lowerText();
    const text = lower ?? this.text(), q = lower ? raw.toLowerCase() : raw;
    const found = [], seen = new Set();
    const add = position => {
      const i = this.indexAt(position);
      if (i < 0 || seen.has(i)) return;
      seen.add(i);
      found.push({ name: this.name(i), rank: this.ranks[i], full: i });
    };
    for (let at = text.indexOf("\n" + q + "\n"); at >= 0 && found.length < limit; at = text.indexOf("\n" + q + "\n", at + 1)) {
      add(at + 1);
    }
    const exact = found.length;
    for (let at = text.indexOf("\n" + q); at >= 0 && found.length < limit; at = text.indexOf("\n" + q, at + 1)) add(at + 1);
    const prefix = found.splice(exact);
    return [...found.sort((a, b) => (a.name === raw ? 0 : 1) - (b.name === raw ? 0 : 1)), ...prefix];
  }
}

// An incremental parser: feed() takes text in any pieces (a line may be split across them), end() finishes.
export function createFullParser(places) {
  let rest = "", line = 0, header = false;
  function parse(data, start, end) {
    line++;
    if (end > start && data.charCodeAt(end - 1) === 13) end--;   // \r\n
    if (!header) {
      if (data.slice(start, end) !== FULL_FORMAT) throw new Error("Not a whole-proof file (mathrpg-full/1).");
      header = true;
      return;
    }
    if (end === start) return;
    const a = data.indexOf("\t", start), b = a < 0 ? -1 : data.indexOf("\t", a + 1);
    const c = b < 0 ? -1 : data.indexOf("\t", b + 1), d = c < 0 ? -1 : data.indexOf("\t", c + 1);
    if (c < 0 || c >= end || a === start || (d >= 0 && d < end)) {
      throw new Error(`Whole-proof file, line ${line}: expected name, rank, x and z.`);
    }
    const rank = Number(data.slice(a + 1, b)), x = Number(data.slice(b + 1, c)), z = Number(data.slice(c + 1, end));
    if (!Number.isInteger(rank) || rank < 0 || rank > 65535 || !Number.isFinite(x) || !Number.isFinite(z)) {
      throw new Error(`Whole-proof file, line ${line}: rank or position is not a number.`);
    }
    places.push(data.slice(start, a), rank, x, z);
  }
  return {
    feed(text) {
      const data = rest + text;
      let start = 0;
      for (let end = data.indexOf("\n"); end >= 0; end = data.indexOf("\n", start)) {
        parse(data, start, end);
        start = end + 1;
      }
      rest = data.slice(start);
      places.flush();
      return places;
    },
    end() {
      if (rest) parse(rest, 0, rest.length);
      rest = "";
      if (!header) throw new Error("Not a whole-proof file (mathrpg-full/1).");
      places.flush();
      return places;
    },
  };
}

export class FullUnsupported extends Error {}

// The file's bytes as text bytes. A server that sends the .gz with Content-Encoding: gzip has the browser unpack it
// already, so the gzip magic number (1f 8b) decides whether it still needs unpacking here.
async function unpacked(body, Decompression) {
  const source = body.getReader();
  const first = await source.read();
  const rest = new ReadableStream({
    start(controller) {
      if (!first.done) controller.enqueue(first.value);
      else controller.close();
    },
    async pull(controller) {
      const { done, value } = await source.read();
      if (done) controller.close();
      else controller.enqueue(value);
    },
    cancel(reason) { return source.cancel(reason); },
  });
  const zipped = !first.done && first.value[0] === 0x1f && first.value[1] === 0x8b;
  return zipped ? rest.pipeThrough(new Decompression("gzip")) : rest;
}

// Fetch, unpack and parse a whole-proof file, calling onProgress(places) after each piece. It gives the page a turn
// every few milliseconds, so the map keeps drawing while the file comes in.
export async function streamFull(url, { palette, height = 1, capacity, signal, onProgress, fetch = globalThis.fetch,
  Decompression = globalThis.DecompressionStream, now = () => performance.now(), pause } = {}) {
  if (typeof Decompression !== "function") {
    throw new FullUnsupported("This browser cannot unpack the whole-proof file (no DecompressionStream). " +
      "The summit is shown as before.");
  }
  const places = new FullPlaces(palette, height, capacity);
  pause ??= () => new Promise(resolve => setTimeout(resolve, 0));
  let turn = now();
  // One address or several parts, read in order into the same places; each part starts with the format line.
  for (const part of Array.isArray(url) ? url : [url]) {
    const response = await fetch(part, { signal });
    if (!response.ok) throw new Error(`${response.status}: ${part}`);
    const parser = createFullParser(places);
    const reader = (await unpacked(response.body, Decompression)).getReader();
    const decoder = new TextDecoder("utf-8", { fatal: true });
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (signal?.aborted) throw signal.reason ?? new DOMException("Aborted", "AbortError");
        if (done) break;
        parser.feed(decoder.decode(value, { stream: true }));
        if (now() - turn > 12) {
          onProgress?.(places);
          await pause();
          turn = now();
        }
      }
      parser.feed(decoder.decode());
      parser.end();
    } finally {
      reader.releaseLock?.();
    }
  }
  onProgress?.(places);
  return places;
}

// What the viewer remembers for this visit of the page: the player's answer per world ("load" or "later") and the
// places once loaded, so a world is asked about once and its file is fetched at most once per visit.
export class FullSession {
  constructor() {
    this.answers = new Map();
    this.loads = new Map();
  }

  // The whole-proof file to offer for `world`, or null: only with World detail "Whole proof" and a mapped world.
  offer(world, wanted) {
    const entry = wanted ? fullWorldFor(world) : null;
    if (!entry) return null;
    return { entry, answer: this.answers.get(world) ?? null };
  }

  answer(world, value) {
    this.answers.set(world, value);
  }

  // The player turned Whole proof on again (View): forget a "Not now", so the question is asked again.
  ask(world) {
    if (this.answers.get(world) === "later") this.answers.delete(world);
  }

  // One download per world and visit, shared by every viewer that shows the world: `job.places` grows while the file
  // comes in, `job.listeners` hear each piece, `job.done` settles with the whole file. A failed download is forgotten,
  // so the next visit of the world asks again.
  load(world, start) {
    let job = this.loads.get(world);
    if (!job) {
      job = { places: null, listeners: new Set() };
      const progress = places => {
        job.places = places;
        for (const listener of job.listeners) listener(places);
      };
      job.done = start(progress).then(places => {
        progress(places);
        return places;
      }, error => {
        this.loads.delete(world);
        this.answers.delete(world);
        throw error;
      });
      this.loads.set(world, job);
    }
    return job;
  }
}

export const canUnpack = (Decompression = globalThis.DecompressionStream) => typeof Decompression === "function";

export const fullSession = new FullSession();
