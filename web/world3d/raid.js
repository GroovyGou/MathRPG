import { position } from "./camera.js";

export async function loadRaid(source, base = document.baseURI) {
  const url = new URL(source, base);
  if (!source || !["http:", "https:"].includes(url.protocol) || url.origin !== new URL(base).origin) {
    throw new Error("Choose a raid JSON file on this site.");
  }
  const response = await fetch(url, { redirect: "error" });
  if (!response.ok) throw new Error(`Raid map returned ${response.status}: ${url.pathname}`);
  return response.json();
}

export function buildRaid(map, world) {
  if (typeof map?.target !== "string" || !Number.isInteger(map.summary?.realm) ||
      !Number.isFinite(map.summary.land_share) || !Array.isArray(map.quests) || !Array.isArray(map.critical_path)) {
    throw new Error("A raid map needs a target, summary, quests and critical path.");
  }
  const quests = map.quests.slice().sort((a, b) =>
    b.impact - a.impact || b.rank - a.rank || (a.name < b.name ? -1 : Number(a.name > b.name)));
  if (!world) return { target: map.target, summary: map.summary, quests };
  const ids = new Map(world.visibleIds.map(id => [world.nodes[id].name, id]));
  for (const [index, quest] of quests.entries()) quests[index] = { ...quest, id: ids.get(quest.name) };
  const scaffolds = new Map(quests.filter(q => q.id !== undefined).map(q => [q.id, q.kind]));
  const target = ids.get(map.target);
  const realm = target === undefined ? new Set() : world.closure(target, world.down, () => true);
  const assumed = new Set();
  let complete = realm.size === map.summary.realm && realm.size > 0;
  for (const quest of quests) {
    if (quest.id === undefined) {
      complete = false;
      continue;
    }
    const above = world.closure(quest.id, world.up, () => true);
    for (const id of above) assumed.add(id);
    if (!realm.has(quest.id) || [...above].filter(id => realm.has(id)).length !== quest.impact + 1) complete = false;
  }
  if ([...assumed].filter(id => realm.has(id)).length !== map.summary.assumed_places) complete = false;
  // An excerpt can omit the road by which a place depends on a quest.
  const unverified = new Set(world.visibleIds.filter(id => !assumed.has(id) && (!complete || !realm.has(id))));
  const chain = map.critical_path.map(item => ids.get(item.name));
  const critical = chain.slice(1).flatMap((q, i) => {
    const p = chain[i];
    if (!scaffolds.has(p) || !scaffolds.has(q) || p === q) return [];
    const a = world.nodes[q], b = world.nodes[p];
    return [{ p, q, a, b, length: Math.hypot(...position(b).map((v, j) => v - position(a)[j])), seed: 0 }];
  });
  return { target: map.target, summary: map.summary, quests, scaffolds, assumed, unverified, complete, critical };
}

export function claimLocal(raidURL, name, claim = false) {
  try {
    const key = `mathrpg:raid-claim:${JSON.stringify([raidURL, name])}`;
    if (claim) localStorage.setItem(key, "1");
    return localStorage.getItem(key) === "1";
  } catch {
    return null;
  }
}

export function showRaid(panel, raid, source, select) {
  const percent = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 4 });
  const { summary, quests } = raid;
  panel.querySelector("#raid-summary").textContent =
    `${quests.length} quests · ${quests.filter(q => q.ready).length} ready · ${percent.format(summary.land_share)} proved`;
  const scope = panel.querySelector("#raid-scope");
  scope.textContent = `Target: ${raid.target}` +
    (select && !raid.complete ? " · partial relief, unverified places are dimmed" : "");
  const url = new URL(source, document.baseURI);
  url.hash = "";
  const most = Math.max(1, ...quests.map(q => q.impact));
  const rows = quests.map(quest => {
    const row = document.createElement("li");
    row.className = "raid-quest";
    row.dataset.ready = String(Boolean(quest.ready));
    const place = document.createElement(select ? "button" : "strong");
    place.textContent = quest.name;
    if (select) {
      place.disabled = quest.id === undefined;
      place.onclick = () => select(quest.id);
    }
    const detail = document.createElement("span");
    detail.className = "dim";
    detail.textContent = `${kindLabel(quest.kind)} · impact ${quest.impact}` +
      (quest.ready ? " · ready" : "") + (place.disabled ? " · outside this scene" : "");
    const facts = document.createElement("span");
    facts.className = "raid-facts";
    facts.textContent = [quest.module, Number.isInteger(quest.rank) ? `rank ${quest.rank}` : "",
      quest.needs?.length ? `waits for ${quest.needs.join(", ")}` : "first in line"].filter(Boolean).join(" · ");
    const bar = document.createElement("span");
    bar.className = "impact-bar";
    bar.setAttribute("aria-hidden", "true");
    const fill = document.createElement("span");
    fill.style.width = `${Math.round(100 * quest.impact / most)}%`;
    bar.append(fill);
    const claim = document.createElement("button");
    claim.setAttribute("aria-label", `Working on it (this device): ${quest.name}`);
    const feedback = document.createElement("span");
    feedback.setAttribute("role", "status");
    function update(claimed) {
      claim.disabled = claimed === true;
      claim.textContent = claimed ? "working on it (saved on this device)" : "working on it (this device)";
      feedback.textContent = claimed === null ? " Local storage unavailable." : "";
    }
    update(claimLocal(url.href, quest.name));
    claim.onclick = () => update(claimLocal(url.href, quest.name, true));
    row.append(place, detail, facts, bar, claim, feedback);
    return row;
  });
  panel.querySelector("ol").replaceChildren(...rows);
  panel.hidden = false;
}

// "sorry" is an unfinished proof; "axiom:<tag>" a result the project assumes for now.
export function kindLabel(kind) {
  if (kind === "sorry") return "unfinished proof (sorry)";
  if (typeof kind === "string" && kind.startsWith("axiom")) {
    const tag = kind.slice(6);
    const known = /^knownin(\d{4}s)$/.exec(tag);
    return `assumed result (axiom${known ? `, known in the ${known[1]}` : tag ? `: ${tag}` : ""})`;
  }
  return String(kind);
}

// The raid as a layer of its world's map (game-shell.md §2, design step 2). In the game, `?raid=1` on
// #/world/<id> turns the layer on when a raid of the registry `raids` ({ id: { map, source, … } }) has that world as
// its map. The viewer still takes the raid file's address in `raid`, as the standalone page always did; these
// helpers translate between the two forms. `base` is the address the viewer resolves `raid` against.
export function raidForWorld(raids, world) {
  return Object.keys(raids).find(id => raids[id].map != null && raids[id].map === world) ?? null;
}

const raidSource = (raid, base) => new URL(raid.source, base).href;

// The raid whose layer the address turns on (raid=1, or the raid file's own address), or null.
export function raidLayer(raids, world, query, base) {
  const id = raidForWorld(raids, world), value = query.get("raid");
  if (!id || value === null || value === "") return null;
  try {
    return value === "1" || new URL(value, base).href === raidSource(raids[id], base) ? id : null;
  } catch {
    return null;
  }
}

// Game address → viewer address: raid=1 becomes the raid file; in a world without a raid it is dropped.
export function viewerRaidQuery(raids, world, query, base) {
  const next = new URLSearchParams(query);
  if (next.get("raid") !== "1") return next;
  const id = raidForWorld(raids, world);
  if (id) next.set("raid", raidSource(raids[id], base));
  else next.delete("raid");
  return next;
}

// Viewer address → game address: the raid file of this world's raid becomes raid=1.
export function gameRaidQuery(raids, world, query, base) {
  const next = new URLSearchParams(query);
  if (next.get("raid") !== "1" && raidLayer(raids, world, next, base)) next.set("raid", "1");
  return next;
}

// #/raid/<id> of a raid with a map opens that world with the layer on: { world, query }. Null: no map (or no raid).
export function raidRedirect(raids, id, query = new URLSearchParams()) {
  const world = Object.hasOwn(raids, id) ? raids[id].map : null;
  if (!world) return null;
  const next = new URLSearchParams(query);
  next.set("raid", "1");
  return { world, query: next };
}

// The mark a raid world carries on the atlas, in words (not colour alone).
export function raidMark(map) {
  if (map.finished) return "Conquered";
  const open = map.summary.quests;
  return `Open raid: ${open} open ${open === 1 ? "quest" : "quests"}`;
}

// Turns the quest names of a board drawn by showRaid into links (href(name)), each marked data-quest. Returns the
// map name → fly, where fly is the board's own "select on the map" action for a quest that is in the scene.
export function linkLayerQuests(panel, href) {
  const flights = new Map();
  for (const row of panel.querySelector("ol")?.children ?? []) {
    if (row.tagName !== "LI") continue;
    const place = [...row.children].find(node => node.tagName);
    if (!place || place.tagName === "A") continue;
    const name = place.textContent;
    const fly = place.tagName === "BUTTON" && !place.disabled ? place.onclick : null;
    const anchor = document.createElement("a");
    anchor.textContent = name;
    anchor.setAttribute("href", href(name));
    anchor.setAttribute("data-quest", name);
    place.replaceWith(anchor);
    flights.set(name, fly);
  }
  return flights;
}
