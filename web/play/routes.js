export const routes = Object.freeze({
  "/": ["home", "./shell.js"],
  "/atlas": ["atlas", "../world3d/app.js"],
  "/world/:id": ["world", "../world3d/app.js"],
  "/encounters": ["encounters", "../index.html"],
  "/encounter/:id": ["encounter", "../index.html"],
  "/raids": ["raids", "../world3d/raid.js"],
  "/raid/:world": ["raid", "../world3d/raid.js"],
  "/stories": ["stories", "./stories.js"],
  "/lab": ["lab", "./lab.js"],
  "/claims": ["claims", "./claims.js"],
  "/help": ["help", "./help.js"],
  "/help/:topic": ["helpTopic", "./help.js"],
  "/settings": ["settings", "./settings.js"],
  "/lessons": ["lessons", "./shell.js"],
  "/lesson/:id": ["lesson", "./shell.js"],
  "/quest/:world/:name": ["quest", "./shell.js"],
  "/workbench": ["workbench", "./shell.js"],
  "/workbench/:world/:name": ["workbenchItem", "./shell.js"],
  "/journal": ["journal", "./shell.js"],
  "/learn": ["learn", "./shell.js"],
  "/mywork": ["mywork", "./shell.js"],
});

// The title screen has three verbs and a settings cog. Play resumes the saved place (see playHash); on a first
// visit it opens the atlas, the one place every world is entered from. Raids are not a menu row: their routes stay.
export const menu = Object.freeze([
  ["Play", "#/atlas"], ["Learn", "#/learn"], ["My work", "#/mywork"],
]);
export const settingsLink = Object.freeze(["Settings", "#/settings"]);

// The screens behind Learn and My work, in order: [label, hash, one-line description].
export const learn = Object.freeze([
  ["Lessons", "#/lessons", "Six short guided steps, from moving on the map to checking your first proof."],
  ["Encounters", "#/encounters", "ε–δ games: play the Prover or the Refuter, and see which side Lean says wins."],
  ["Aphorisms and frames", "#/stories", "Short claims about mathematics, measured: which survive a change of frame."],
  ["Aphorism lab", "#/lab", "Test a claim of your own on Mathlib or a toy model, and look for the smallest model where it fails."],
  ["Claims", "#/claims", "Every public claim of the project: its kind, its status, its evidence and the command that reproduces it."],
  ["Help", "#/help", "How the game works, controls, shapes and colours, fog, gateways, run categories and sources."],
]);
export const mywork = Object.freeze([
  ["Journal", "#/journal", "The proofs a check provider saved for you, and this tab’s scratch work."],
  ["Workbench", "#/workbench", "Edit a Lean proof, write LaTeX notes and build an argument scene."],
]);

export const mapScreens = Object.freeze(["atlas", "world", "raids", "raid", "quest"]);

function mapRoute(last) {
  const route = typeof last === "string" && last.startsWith("#/") ? parseRoute(last) : null;
  return route && mapScreens.includes(route.name) ? route : null;
}

export function playHash(last) {
  return mapRoute(last) ? last : menu[0][1];
}

export function playLabel(last, labels = {}) {
  const route = mapRoute(last);
  if (!route) return menu[0][0];
  const parts = trail(route, labels);
  return `Continue: ${(parts[2] ?? parts[1]).label}`;
}

export function parseRoute(hash) {
  const [path, query = ""] = (hash.slice(1) || "/").split(/\?(.*)/s);
  const parts = path.split("/");
  for (const [pattern, [name]] of Object.entries(routes)) {
    const keys = pattern.split("/");
    if (keys.length !== parts.length) continue;
    if (!keys.every((key, i) => key.startsWith(":") ? parts[i] : key === parts[i])) continue;
    try {
      const args = Object.fromEntries(keys.flatMap((key, i) =>
        key.startsWith(":") ? [[key.slice(1), decodeURIComponent(parts[i])]] : []));
      return { name, args, query: new URLSearchParams(query) };
    } catch {
      return null;
    }
  }
  return null;
}

export function routeHash(name, args = {}, query = new URLSearchParams()) {
  const pattern = Object.keys(routes).find(key => routes[key][0] === name);
  const path = pattern.replace(/:(\w+)/g, (_, key) => encodeURIComponent(args[key]));
  const suffix = query.toString();
  return "#" + path + (suffix ? "?" + suffix : "");
}

export const legacyPage = new URL("../world3d/", import.meta.url);

export function viewerAddress(route) {
  const url = new URL(legacyPage);
  url.search = route.query.toString();
  if (route.name === "atlas") url.searchParams.set("atlas", "");
  else url.searchParams.set("scene", route.args.id);
  return url;
}

export function gameViewerHash(address) {
  const url = new URL(address);
  const params = new URLSearchParams(url.search);
  const world = params.get("scene") || "ivt";
  const atlas = params.has("atlas");
  const place = new URLSearchParams(url.hash.slice(1)).get("p") ?? params.get("place");
  for (const key of ["scene", "atlas", "place"]) params.delete(key);
  if (place !== null && !atlas) params.set("place", place);
  return atlas ? routeHash("atlas", {}, params) : routeHash("world", { id: world }, params);
}

// The location trail above every screen (design step 4): where the player is, from the menu down. Each part is
// { label, href }; the last part is the current page and has no href. `labels` gives names the shell knows:
// `worlds` (world id → label, from the atlas), `help` (topic → title) and `raids` (raid id → { map, title }; a raid
// whose `map` is null has no world, so its board hangs under Raids). Unknown ids show as they are.
export function trail(route, labels = {}) {
  const part = (label, href) => ({ label, href });
  const worldLabel = id => labels.worlds?.[id] ?? id;
  // Links into the map keep the map's own settings (layout, colour, a lesson), as M and Back do.
  const query = new URLSearchParams(route?.name === "atlas" || route?.name === "world" ? route.query : "");
  query.delete("place");
  query.delete("raid");
  query.delete("quest");
  const menuPart = part("Menu", "#/"), learnPart = part("Learn", "#/learn"), workPart = part("My work", "#/mywork");
  const atlasPart = part("Atlas", routeHash("atlas", {}, query));
  const worldPart = id => part(worldLabel(id), routeHash("world", { id }, query));
  // A raid with a map is a layer of that map (design step 2): its board is the world with ?raid=1.
  const layerPart = id => {
    const layer = new URLSearchParams(query);
    layer.set("raid", "1");
    return part("Raid board", routeHash("world", { id }, layer));
  };
  const raidParts = id => {
    const raid = labels.raids?.[id];
    return raid?.map === null ? [part("Raids", "#/raids"), part(raid.title ?? id, routeHash("raid", { world: id }))]
      : [worldPart(raid?.map ?? id), layerPart(raid?.map ?? id)];
  };
  const hasRaid = id => Object.values(labels.raids ?? {}).some(raid => raid.map === id);
  const args = route?.args ?? {};
  let parts;
  switch (route?.name) {
    case "home": return [];
    case "learn": parts = [menuPart, learnPart]; break;
    case "lessons": parts = [menuPart, learnPart, part("Lessons")]; break;
    case "lesson": parts = [menuPart, learnPart, part("Lessons", "#/lessons"), part(`Lesson ${args.id}`)]; break;
    case "encounters": parts = [menuPart, learnPart, part("Encounters")]; break;
    case "encounter": parts = [menuPart, learnPart, part("Encounters", "#/encounters"), part(args.id)]; break;
    case "stories": parts = [menuPart, learnPart, part("Aphorisms and frames")]; break;
    case "lab": parts = [menuPart, learnPart, part("Aphorism lab")]; break;
    case "claims": parts = [menuPart, learnPart, part("Claims")]; break;
    case "help": parts = [menuPart, learnPart, part("Help")]; break;
    case "helpTopic": parts = [menuPart, learnPart, part("Help", "#/help"), part(labels.help?.[args.topic] ?? args.topic)];
      break;
    case "mywork": parts = [menuPart, workPart]; break;
    case "journal": parts = [menuPart, workPart, part("Journal")]; break;
    case "workbench": parts = [menuPart, workPart, part("Workbench")]; break;
    case "workbenchItem": parts = [menuPart, workPart, part("Workbench", "#/workbench"), part(args.name)]; break;
    case "atlas": parts = [menuPart, atlasPart]; break;
    case "world": {
      // With the raid layer on: Menu › Atlas › world › Raid board › the open quest card (or the place).
      const layer = route.query.get("raid") && hasRaid(args.id);
      const place = (layer && route.query.get("quest")) || route.query.get("place");
      parts = [menuPart, atlasPart, worldPart(args.id), ...(layer ? [layerPart(args.id)] : []),
        ...(place ? [part(place)] : [])];
      break;
    }
    case "raids": parts = [menuPart, atlasPart, part("Raids")]; break;
    case "raid": parts = [menuPart, atlasPart, ...raidParts(args.world)]; break;
    case "quest": parts = [menuPart, atlasPart, ...raidParts(args.world), part(args.name)]; break;
    case "settings": parts = [menuPart, part("Settings")]; break;
    default: parts = [menuPart, part("Screen not found")];
  }
  return parts.map(({ label }, i) => i === parts.length - 1 ? { label } : parts[i]);
}
