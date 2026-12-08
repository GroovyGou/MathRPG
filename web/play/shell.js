import { mount, update, unmount } from "../world3d/app.js";
import { loadAtlas } from "../world3d/atlas.js";
import { buildRaid, gameRaidQuery, linkLayerQuests, loadRaid, raidForWorld, raidLayer, raidMark, raidRedirect,
  showRaid, viewerRaidQuery } from "../world3d/raid.js";
import { gameViewerHash, learn, legacyPage, mapScreens, menu, mywork, parseRoute, playHash, playLabel, routeHash,
  settingsLink, trail, viewerAddress } from "./routes.js";
import { clearProgress, readSave, resetSettings, showSettings, writeSave } from "./settings.js";
import { topics } from "./help.js";
import { showStories } from "./stories.js";
import { showLab } from "./lab.js";
import { showClaims } from "./claims.js";
import { el, linkRaidQuests, showPanelQuest, showQuest, usePlayStyles } from "./quest.js";
import { showWorkbench } from "./workbench/index.js";
import { renderScratch } from "./workbench/scratch.js";
import { showJournal } from "./journal.js";
import { mountConsole } from "./console.js";
import { createLessonGuide } from "./lessons.js";
import { watchLoading } from "./loader.js";
import { startBackdrop } from "./backdrop.js";

const title = "MathRPG: Army of Truth";
const subtitle = "Platonist Playground";   // since 25.11.2026 (was "neo-Platonist's Playground", 23.11)
const main = document.getElementById("screen");
const screen = document.createElement("div");
const instructions = document.createElement("aside");
instructions.className = "lesson-guide";
instructions.setAttribute("aria-label", "Lesson guide");
main.replaceChildren(instructions, screen);
const loader = document.getElementById("loader");
if (loader) watchLoading(main, loader);
const guide = createLessonGuide(instructions, screen, hash => { location.hash = hash; });
const save = readSave();
const canvas = document.createElement("canvas");
const isViewer = route => route?.name === "atlas" || route?.name === "world";
const isEncounter = route => route?.name === "encounters" || route?.name === "encounter";
const frameAddress = new URL("../index.html?play=1", import.meta.url);
// The raids, in board order. `map` is the world to show beside the board (null: no world yet); `cards` marks a raid
// whose quests have quest cards (topology/flt-quests.json).
const raids = {
  flt: {
    title: "Fermat’s Last Theorem", source: new URL("../../rank/raid-flt.json", import.meta.url), map: "flt",
    cards: true,
    about: "The FLT project led by Kevin Buzzard (Imperial College London) is writing a proof of Fermat’s Last " +
      "Theorem in Lean: xⁿ + yⁿ = zⁿ has no solution in positive integers when n ≥ 3.",
    board: "Each quest below is an open place in the FLT project: an unfinished proof (sorry) or a result the " +
      "project assumes for now.",
  },
  masullo: {
    title: "Riemann hypothesis: Masullo’s route", source: new URL("../../rank/raid-masullo.json", import.meta.url),
    map: null,
    about: "The open Lean project riemann-masullo (Ryan McCorvie and contributors) formalises A. M. Masullo’s draft " +
      "“The Music of the Primes” page by page. One step on the way to the Riemann hypothesis, the trace formula " +
      "of Theorem 12.5.1.1, is still an unfinished proof, so the rank shown is a lower bound.",
    board: "Each quest below is an open place on the route: an unfinished proof (sorry). The project notes that, " +
      "in Lean, this gap is equivalent to the paper’s main claim.",
  },
  rh: {
    title: "Riemann hypothesis", source: new URL("../../rank/raid-rh.json", import.meta.url), map: "rh",
    about: "Levent Alpöge’s Lean formalisation of the proof of the Riemann hypothesis, measured at its main " +
      "version. Lean checks it on the three standard axioms: no open quest is left, so every place under the goal " +
      "is proved and the raid is conquered.",
    board: "",
  },
};
// The raid maps, loaded once per visit (the board, the raid layer's panel and the atlas marks share them).
const raidMaps = new Map();
function raidMap(id) {
  if (!raidMaps.has(id)) {
    raidMaps.set(id, loadRaid(raids[id].source.href).catch(error => {
      raidMaps.delete(id);
      throw error;
    }));
  }
  return raidMaps.get(id);
}
// The address that turns on a raid's layer on its map (design step 2), keeping the map's other settings.
function raidLayerHash(id, query = new URLSearchParams()) {
  const next = new URLSearchParams(query);
  for (const key of ["place", "quest"]) next.delete(key);
  next.set("raid", "1");
  return routeHash("world", { id: raids[id].map }, next);
}
let atlasRequest, renderedRoute, renderedHash, frame, generation = 0;
let pending = null;   // aborts the previous screen's requests on navigation
let tools;            // the drawer beside the map, made once and kept while you move between worlds

// The location trail at the top of every screen (design step 4). World names come from the atlas once it is loaded;
// until then, and for a world the atlas does not know, the trail shows the world's id.
const trailNav = document.querySelector(".game-trail");
const trailLabels = {
  worlds: {},
  help: Object.fromEntries(Object.entries(topics).map(([id, [label]]) => [id, label])),
  raids: Object.fromEntries(Object.entries(raids).map(([id, { map, title }]) => [id, { map, title }])),
};
let worldLabels = null;   // the request that fills trailLabels.worlds

function requestAtlas() {
  atlasRequest ??= loadAtlas().catch(error => {
    atlasRequest = null;
    throw error;
  });
  return atlasRequest;
}

function showTrail() {
  if (!trailNav) return;
  const route = renderedRoute;
  if (["atlas", "world", "raid", "quest"].includes(route?.name) && !worldLabels) {
    worldLabels = requestAtlas().then(atlas => {
      for (const [id, region] of atlas.regions) trailLabels.worlds[id] = region.label;
      showTrail();
    }, () => { worldLabels = null; });
  }
  const parts = trail(route, trailLabels);
  const items = parts.map(({ label, href }) => {
    const item = href ? link(label, href) : el("span", label, { "aria-current": "page" });
    item.title = label;   // a shortened part still shows its whole name on hover
    const li = el("li");
    li.append(item);
    return li;
  });
  trailNav.querySelector("ol").replaceChildren(...items);
  trailNav.hidden = !parts.length;
}

function applyTheme() {
  document.documentElement.dataset.theme = "dark";
  document.documentElement.dataset.reducedMotion = String(save.settings.reducedMotion === true);
}

function remember(hash, route) {
  if (route && mapScreens.includes(route.name)) {
    save.last = hash;
    writeSave(save);
  }
}

function link(label, hash) {
  const anchor = document.createElement("a");
  anchor.href = hash;
  anchor.textContent = label;
  return anchor;
}

function card(heading) {
  const section = document.createElement("section");
  section.className = "screen-card";
  const h1 = document.createElement("h1");
  h1.tabIndex = -1;
  h1.textContent = heading;
  section.append(h1);
  screen.replaceChildren(section);
  h1.focus();
  return section;
}

function list(root, items, className = "") {
  const ul = document.createElement("ul");
  ul.className = className;
  for (const [label, hash] of items) {
    const li = document.createElement("li");
    const item = hash ? link(label, hash) : document.createElement("span");
    item.textContent = label;
    li.append(item);
    ul.append(li);
  }
  root.append(ul);
}

// A gear drawn with lines only, so it takes the text colour in every theme.
const cogIcon = `<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false" fill="none"
  stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/>
  <path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>
  <circle cx="12" cy="12" r="6.5"/></svg>`;

function home() {
  const root = card(title);
  root.classList.add("title-screen");
  const shield = el("img", null, { class: "title-mark", src: new URL("../art/brand/mathrpg-shield.svg", import.meta.url).href,
    alt: "", width: "96", height: "115" });
  root.querySelector("h1").before(shield);
  const studio = el("p", null, { class: "studio-line" });
  studio.append(el("img", null, { src: new URL("../art/brand/groove-studies-mark.svg", import.meta.url).href, alt: "",
    width: "28", height: "28" }), "A Groove Studies game");
  const tagline = document.createElement("p");
  tagline.className = "tagline";
  tagline.textContent = subtitle;
  root.querySelector("h1").after(tagline);
  const navigation = document.createElement("nav");
  navigation.setAttribute("aria-label", "Main menu");
  list(navigation, menu.map(([label, hash], i) => i ? [label, hash] : [playLabel(save.last, trailLabels), playHash(save.last)]),
    "main-menu");
  const play = navigation.querySelector("a");
  if (play && play.textContent !== menu[0][0]) {
    requestAtlas().then(atlas => {
      for (const [id, region] of atlas.regions) trailLabels.worlds[id] = region.label;
      if (play.isConnected) play.textContent = playLabel(save.last, trailLabels);
    }, () => {});
  }
  const site = document.querySelector('meta[name="mathrpg-site"]')?.content;
  if (site) {
    const back = link("Site", new URL(site, location.href).href);
    back.className = "site-link";
    navigation.append(back);
  }
  const [label, hash] = settingsLink;
  const cog = link("", hash);
  cog.className = "settings-cog";
  cog.setAttribute("aria-label", label);
  cog.title = label;
  cog.innerHTML = cogIcon;
  root.append(navigation, cog, studio);
  titleBackdrop(pending?.signal);
}

const pauseIcon = `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false" fill="currentColor">
  <rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>`;
const playIcon = `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false" fill="currentColor">
  <path d="M8 5.5v13l10.5-6.5z"/></svg>`;

function titleBackdrop(signal) {
  const body = document.body;
  const canvas = el("canvas", null, { class: "title-backdrop", "aria-hidden": "true" });
  const button = el("button", null, { class: "backdrop-toggle", type: "button" });
  body.append(canvas, button);
  body.classList.add("title-live");
  const style = getComputedStyle(document.documentElement);
  const colors = ["--interactive", "--brand"].map(name => style.getPropertyValue(name).trim() || undefined);
  const reduced = save.settings.reducedMotion === true || matchMedia("(prefers-reduced-motion: reduce)").matches;
  const show = on => {
    const label = on ? "Stop the background animation" : "Play the background animation";
    button.setAttribute("aria-label", label);
    button.title = label;
    button.innerHTML = on ? pauseIcon : playIcon;
    body.dataset.backdrop = on ? "on" : "off";
  };
  const motion = startBackdrop(canvas, { playing: !reduced && save.settings.backdrop !== false, signal,
    colors: colors[0] ? colors : undefined, onChange: show });
  button.addEventListener("click", () => {
    motion.toggle();
    if (motion.playing()) delete save.settings.backdrop;
    else save.settings.backdrop = false;
    writeSave(save);
  });
  let resume = false;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      resume = motion.playing();
      motion.pause();
    } else if (resume) {
      resume = false;
      motion.play();
    }
  }, { signal });
  signal?.addEventListener("abort", () => {
    canvas.remove();
    button.remove();
    body.classList.remove("title-live");
    delete body.dataset.backdrop;
  }, { once: true });
}

// Learn and My work: a short list of screens, each with one line on what it is for.
function hub(heading, items) {
  const root = card(heading);
  root.classList.add("hub-screen");
  const ul = el("ul", null, { class: "hub-list" });
  for (const [label, hash, about] of items) {
    const id = `hub-${hash.slice(2)}`;
    const item = link(label, hash);
    item.setAttribute("aria-describedby", id);
    const li = el("li");
    li.append(item, el("p", about, { id, class: "dim" }));
    ul.append(li);
  }
  root.append(ul, link("Main menu", "#/"));
}

// The viewer reads and writes its own addresses (web/world3d/?scene=…&raid=<raid file>); the game's address says
// raid=1 for a world's raid layer. These two translate between them.
function viewerHref(route) {
  const url = viewerAddress(route);
  if (route?.name === "world") url.search = viewerRaidQuery(raids, route.args.id, url.searchParams, legacyPage).toString();
  return url;
}

function gameHash(address) {
  const hash = gameViewerHash(address);
  const route = parseRoute(hash);
  if (route?.name !== "world" || !(route.query.has("raid") || route.query.has("quest"))) return hash;
  const query = gameRaidQuery(raids, route.args.id, route.query, legacyPage);
  // A quest card belongs to the raid layer: it does not follow you through a gateway into another world.
  if (!raidLayer(raids, route.args.id, query, legacyPage)) query.delete("quest");
  return routeHash("world", route.args, query);
}

function setViewerAddress(method, state, address) {
  const hash = gameHash(address);
  const route = parseRoute(hash);
  history[method](state, "", hash);
  renderedRoute = route;
  renderedHash = hash;
  remember(hash, route);
  showTrail();   // the viewer rewrote the address: a new place or world
  syncRaidLayer();
  if (route.query.has("lesson")) guide.arrive(route);
}

function openViewer(route, previous) {
  const wasViewer = isViewer(previous);
  if (wasViewer && route.name === previous.name && update(viewerHref(route).href)) return syncRaidLayer();
  const viewer = document.createElement("section");
  viewer.className = "viewer";
  viewer.setAttribute("aria-label", route.name === "atlas" ? "Atlas" : "3D world");
  viewer.tabIndex = -1;
  const layout = document.createElement("div");
  layout.className = "viewer-layout";
  layout.append(viewer, tools.drawer);
  screen.replaceChildren(layout);
  viewer.focus();
  const adapter = {
    get state() { return history.state; },
    pushState: (state, _, address) => setViewerAddress("pushState", state, address),
    replaceState: (state, _, address) => setViewerAddress("replaceState", state, address),
    address: address => new URL(gameHash(address), location.href),
  };
  const mounted = mount(viewer, {
    canvas, atlasRequest: requestAtlas(), fold: wasViewer && route.name !== previous.name,
    settings: save.settings,
    getHref: () => viewerHref(renderedRoute).href,
    history: adapter,
    openWorld: id => {
      const query = new URLSearchParams(renderedRoute.query);
      query.delete("place");
      query.delete("raid");
      query.delete("quest");
      location.hash = id ? routeHash("world", { id }, query) : routeHash("atlas", {}, query);
    },
    encounterHref: address => {
      const id = address.searchParams.get("encounter");
      return id ? routeHash("encounter", { id }) : "#/encounters";
    },
  });
  // mount() writes the viewer's markup before it waits for data, so the switches can join the others now.
  attachRaidLayer(viewer);
  viewer.querySelector("#view-toggles")?.append(tools.toggle);
  tools.sync();
  if (!wasViewer) tools.refresh();
  if (route.name === "atlas") showAtlasRaids(viewer);
  syncRaidLayer();
  void mounted.then(() => {
    syncRaidLayer();
    raidFocus = null;
  });
}

// The raid layer (game-shell.md §2, design step 2). In a world that has a raid, a Raid switch beside View and Key
// turns the layer on in the address (?raid=1): the viewer then draws the raid's quests as scaffolding with the
// assumed land and the critical path (renderer.js, as with the standalone page's raid parameter), and its raid
// panel becomes a side panel with the board: stats and land bar, quests by impact with "working on it", the critical
// path, or "Conquered". A quest opens its card in the same panel (?quest=<name>) and flies the map to its place.
let layer = null;       // { viewer, panel, toggle, controller, id, quest, flights, card }
let raidFocus = null;   // where the focus goes once the layer is redrawn: "panel", "toggle" or { quest }

function attachRaidLayer(viewer) {
  layer?.controller.abort();
  const controller = new AbortController(), { signal } = controller;
  const toggle = el("button", "Raid", { id: "raid-toggle", type: "button", "aria-pressed": "false",
    "aria-controls": "raid", title: "Raid: a big formal proof with open quests. Shows its quests on this map." });
  toggle.hidden = true;
  viewer.querySelector("#view-toggles")?.append(toggle);
  const panel = viewer.querySelector("#raid");
  const current = layer = { viewer, panel, toggle, controller, id: null, quest: null, flights: new Map(), card: null };
  toggle.onclick = () => setRaidLayer(toggle.getAttribute("aria-pressed") !== "true");
  if (!panel) return;
  panel.classList.add("raid-layer");
  const close = panel.querySelector("#raid-close");
  close.hidden = false;
  close.onclick = () => setRaidLayer(false);
  panel.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();   // the map's own Esc clears the selection; here it closes the card, then the board
    if (current.quest) closeRaidQuest();
    else setRaidLayer(false);
  }, { signal });
  // The viewer redraws the board's rows (again when you come back through a gateway); name them as links each time.
  const observer = new MutationObserver(() => decorateRaid());
  observer.observe(panel.querySelector("ol"), { childList: true });
  signal.addEventListener("abort", () => {
    observer.disconnect();
    current.card?.abort();
  }, { once: true });
}

function setRaidLayer(on) {
  const route = renderedRoute;
  if (route?.name !== "world") return;
  const query = new URLSearchParams(route.query);
  query.delete("quest");
  if (on) query.set("raid", "1");
  else query.delete("raid");
  raidFocus = on ? "panel" : "toggle";
  location.hash = routeHash("world", route.args, query);
}

function questHash(name) {
  const query = new URLSearchParams(renderedRoute.query);
  query.delete("place");
  query.set("raid", "1");
  query.set("quest", name);
  return routeHash("world", renderedRoute.args, query);
}

function closeRaidQuest() {
  const query = new URLSearchParams(renderedRoute.query);
  raidFocus = { quest: query.get("quest") };
  query.delete("quest");
  location.hash = routeHash("world", renderedRoute.args, query);
}

function decorateRaid() {
  if (!layer?.panel || !layer.id || !raids[layer.id].cards || renderedRoute?.name !== "world") return;
  const flights = linkLayerQuests(layer.panel, questHash);
  if (flights.size) layer.flights = flights;
  for (const anchor of layer.panel.querySelectorAll("a[data-quest]")) {
    const href = questHash(anchor.dataset.quest);
    if (anchor.getAttribute("href") !== href) anchor.setAttribute("href", href);
  }
}

function syncRaidLayer() {
  if (!layer || !layer.viewer.isConnected) return;
  const route = renderedRoute;
  const world = route?.name === "world" ? route.args.id : null;
  const id = world && raidForWorld(raids, world);
  const on = Boolean(id && raidLayer(raids, world, route.query, legacyPage));
  const { toggle, panel } = layer;
  toggle.hidden = !id;
  toggle.setAttribute("aria-pressed", String(on));
  if (id) toggle.title = `${on ? "Hide" : "Show"} the raid on this map: ${raids[id].title}`;
  if (raidFocus === "toggle" && !toggle.hidden) {
    toggle.focus();
    raidFocus = null;
  }
  if (!on || !panel || panel.hidden) return;
  if (layer.id !== id) {
    layer.id = id;
    layer.quest = null;
    panel.querySelector("#raid-title").textContent = `Raid board: ${raids[id].title}`;
    raidMap(id).then(map => {
      if (layer?.panel === panel && layer.id === id) fillRaidBoard(panel.querySelector("#raid-board"), map, "h3");
    }, error => {
      if (layer?.panel === panel) panel.querySelector(".raid-overview").textContent = error.message;
    });
  }
  decorateRaid();
  const quest = raids[id].cards ? route.query.get("quest") : null;
  if (quest !== layer.quest) showRaidQuest(quest);
  if (raidFocus === "panel") {
    panel.querySelector("#raid-title").focus();
    raidFocus = null;
  }
}

function showRaidQuest(name) {
  const { panel } = layer;
  const board = panel.querySelector("#raid-board"), box = panel.querySelector("#raid-card");
  const inside = panel.contains(document.activeElement);
  const previous = layer.quest;
  layer.quest = name;
  layer.card?.abort();
  layer.card = null;
  if (!name) {
    box.hidden = true;
    box.replaceChildren();
    board.hidden = false;
    const back = raidFocus?.quest ?? previous;
    const anchor = [...board.querySelectorAll("a[data-quest]")].find(node => node.dataset.quest === back);
    if (anchor && (inside || raidFocus?.quest)) anchor.focus();
    if (raidFocus?.quest !== undefined) raidFocus = null;
    return;
  }
  board.hidden = true;
  box.hidden = false;
  layer.card = new AbortController();
  const query = new URLSearchParams(renderedRoute.query);
  query.delete("quest");
  usePlayStyles();
  void showPanelQuest(box, { world: layer.id, name }, { signal: layer.card.signal,
    boardHref: routeHash("world", renderedRoute.args, query) });
  layer.flights.get(name)?.();   // select the quest's place and fly to it, when the scene has it
  if (inside) box.querySelector("h3")?.focus();
}

// The atlas marks the worlds that have a raid, in words: an open raid with its open quests, or "Conquered". The
// Raids link opens the index of every raid (raids left the main menu in design step 1).
function showAtlasRaids(viewer) {
  const row = viewer.querySelector(".title-row");
  if (!row) return;
  const nav = el("nav", null, { class: "atlas-raids", "aria-label": "Raids" });
  const items = el("ul");
  nav.append(link("Raids", "#/raids"), items);
  row.after(nav);
  for (const [id, raid] of Object.entries(raids)) {
    if (!raid.map) continue;
    const name = el("span", trailLabels.worlds[raid.map] ?? raid.title, { class: "raid-world" });
    const mark = el("span", "loading the raid…", { class: "raid-mark" });
    const anchor = link("", raidLayerHash(id, renderedRoute?.query));
    anchor.replaceChildren(name, ": ", mark);
    anchor.dataset.raid = id;
    const item = el("li");
    item.append(anchor);
    items.append(item);
    raidMap(id).then(map => {
      mark.textContent = raidMark(map);
      mark.dataset.state = map.finished ? "conquered" : "open";
    }, () => { mark.textContent = "raid map unavailable"; });
    requestAtlas().then(atlas => {
      const label = atlas.regions.get(raid.map)?.label;
      if (label) name.textContent = label;
    }, () => {});
  }
}

// Tools beside the map: the scratch workbench (Lean, LaTeX, scenes) and the journal, in a drawer that keeps the 3D
// view and its camera where they are. Going to another screen is the location trail's job (design step 5).
function createTools() {
  const drawer = el("aside", null, { class: "tools-drawer", id: "tools-drawer", "aria-labelledby": "tools-title" });
  drawer.hidden = true;
  const toggle = el("button", "Tools", { id: "tools-toggle", "aria-pressed": "false", "aria-controls": "tools-drawer",
    "aria-keyshortcuts": "T", title: "Workbench and journal beside the map (T)" });
  const head = el("div", null, { class: "tools-head" });
  const close = el("button", "×", { "aria-label": "Close tools", title: "Close (T or Esc)" });
  head.append(el("h2", "Tools", { id: "tools-title", tabindex: "-1" }), close);
  const tabs = el("div", null, { role: "tablist", "aria-label": "Tools" });
  const panels = [];
  let controller = null;
  const fill = {
    workbench(panel) {
      panel.append(el("p", "Your scratch Lean file, LaTeX notes and video scene, beside the map. Quests and their " +
        "checks are on the full workbench.", { class: "dim" }), link("Open the full workbench", "#/workbench"));
      const body = el("div", null, { class: "tools-scratch" });
      panel.append(body);
      renderScratch(body);
    },
    journal(panel, signal) { void showJournal(panel, { signal }); },
  };
  function refill(id, panel) {
    controller?.abort();
    controller = new AbortController();
    usePlayStyles();
    panel.replaceChildren();
    fill[id](panel, controller.signal);
  }
  function current() {
    return panels.find(([, tab]) => tab.getAttribute("aria-selected") === "true")?.[0];
  }
  for (const [id, label] of [["workbench", "Workbench"], ["journal", "Journal"]]) {
    const tab = el("button", label, { role: "tab", id: `tools-tab-${id}`, "aria-controls": `tools-${id}` });
    const panel = el("div", null, { role: "tabpanel", id: `tools-${id}`, "aria-labelledby": tab.id, class: "tools-panel" });
    tab.onclick = () => select(id);
    tab.onkeydown = event => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const ids = Object.keys(fill), next = ids[(ids.indexOf(id) + step + ids.length) % ids.length];
      select(next);
      drawer.querySelector(`#tools-tab-${next}`).focus();
    };
    tabs.append(tab);
    panels.push([id, tab, panel]);
  }
  drawer.append(head, tabs, ...panels.map(([, , panel]) => panel));
  function select(id) {
    for (const [other, tab, panel] of panels) {
      const on = other === id;
      tab.setAttribute("aria-selected", on);
      tab.tabIndex = on ? 0 : -1;
      panel.hidden = !on;
      if (on) refill(other, panel);
    }
  }
  function open(on, focus = true) {
    drawer.hidden = !on;
    toggle.setAttribute("aria-pressed", on);
    if (on) {
      select(current() ?? "workbench");
      if (focus) drawer.querySelector("h2").focus();
    } else {
      controller?.abort();
      controller = null;
      if (focus && toggle.isConnected) toggle.focus();
    }
  }
  toggle.onclick = () => open(drawer.hidden);
  close.onclick = () => open(false);
  drawer.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.stopPropagation();
      open(false);
    }
  });
  window.addEventListener("keydown", event => {
    if (event.key.toLowerCase() !== "t" || event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
    if (!isViewer(renderedRoute) || event.target.closest?.("input, select, textarea, [contenteditable], dialog")) return;
    event.preventDefault();
    open(drawer.hidden);
  });
  const refresh = () => {
    const id = current();
    if (!drawer.hidden && id) select(id);
  };
  return { drawer, toggle, refresh, sync: () => toggle.setAttribute("aria-pressed", !drawer.hidden) };
}

function openEncounter(previous) {
  if (!frame) {
    const section = document.createElement("section");
    section.className = "frame-heading";
    const heading = document.createElement("h1");
    heading.textContent = "Encounters";
    heading.tabIndex = -1;
    const feedback = document.createElement("p");
    feedback.setAttribute("role", "status");
    const back = el("nav", "", { class: "frame-links", "aria-label": "Encounter links" });
    back.append(link("All encounters", "#/encounters"), link("Main menu", "#/"));
    frame = document.createElement("iframe");
    frame.title = "MathRPG encounters, relief, paper and ledger";
    frame.className = "encounter-frame";
    frame.src = frameAddress;
    const element = frame;
    element.onload = () => {
      if (frame !== element) return;
      element.contentWindow?.addEventListener("game-encounter", event => {
        if (event.detail !== renderedRoute.args.id) location.hash = routeHash("encounter", { id: event.detail });
      });
      // The frame takes the height of its content, so the page has one scroll bar, not two.
      const body = element.contentDocument?.body;
      if (body && typeof ResizeObserver === "function") {
        const fit = () => { element.style.height = `${Math.max(320, Math.ceil(body.getBoundingClientRect().height) + 4)}px`; };
        new ResizeObserver(fit).observe(body);
        fit();
      }
      syncEncounter();
      guide.frameReady(element.contentDocument);
    };
    section.append(heading, back, feedback);
    screen.replaceChildren(section, frame);
    heading.focus();
  }
  syncEncounter();
  if (previous?.args.id !== renderedRoute.args.id && frame.contentWindow?.showGameEncounter) {
    guide.frameReady(frame.contentDocument);
  }
}

function syncEncounter() {
  const sync = frame?.contentWindow?.showGameEncounter;
  if (sync) {
    const found = sync(renderedRoute.args.id, "dark");
    screen.querySelector("[role=status]").textContent = found ? "" : "Encounter not found. Choose one from the list.";
  }
}

const count = new Intl.NumberFormat("en");
const share = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 2 });

// Stat tiles and the land bar of a raid map (rank/raid-*.json).
function raidStats(map) {
  const { summary } = map;
  const tiles = el("dl", null, { class: "raid-stats" });
  for (const [name, value, note] of [
    ["Target rank", count.format(map.target_rank), "longest chain under the goal"],
    ["Places under the goal", count.format(summary.realm), "everything the goal stands on"],
    ["Proved", share.format(summary.land_share), `${count.format(summary.land)} places proved without a gap`],
    ["Resting on quests", count.format(summary.assumed_places), "places resting on an open quest"],
    ["Quests", count.format(summary.quests), `${count.format(summary.ready_quests)} ready to start`],
  ]) {
    const tile = el("div");
    tile.append(el("dt", name), el("dd", value), el("dd", note, { class: "dim" }));
    tiles.append(tile);
  }
  const bar = el("div", null, { class: "land-bar", role: "img",
    "aria-label": `${share.format(summary.land_share)} of the places under the goal are proved; ` +
      `${count.format(summary.assumed_places)} places rest on an open quest` });
  const land = el("span", null, { class: "land" });
  land.style.width = `${100 * summary.land_share}%`;
  bar.append(land, el("span", null, { class: "assumed" }));
  return [tiles, bar];
}

// What a board shows beyond showRaid's rows, on the board screen and in the raid layer's panel: the stats and land
// bar, "Conquered" with the axioms line for a finished raid, and the critical path. `level` is the heading level.
function fillRaidBoard(panel, map, level = "h2") {
  panel.querySelector(".raid-overview")?.replaceChildren(...raidStats(map));
  const quests = panel.querySelector('ol[aria-label="Quests by impact"]');
  panel.querySelector(".raid-conquered")?.remove();
  if (map.finished && quests) {
    const heading = panel.querySelector(".raid-quests-heading");
    if (heading) heading.textContent = "Conquered";
    quests.hidden = true;   // kept (hidden), so the viewer can redraw its rows
    quests.after(el("p", `No open quests. Lean’s check of ${map.target} lists only ` +
      `${map.finished.axioms.join(", ")}: every one of its ${count.format(map.summary.realm)} places under the goal ` +
      "is proved.",
    { class: "raid-conquered" }));
  }
  const box = panel.querySelector(".raid-path");
  if (box && map.critical_path?.length) {
    const path = el("ol", null, { class: "critical-path", "aria-label": "Critical path" });
    for (const step of map.critical_path) {
      const item = el("li");
      item.append(el("span", step.name, { class: "path-name" }),
        el("span", `${step.module} · rank ${step.rank}`, { class: "dim" }));
      path.append(item);
    }
    box.replaceChildren(el(level, "Critical path"),
      el("p", "The longest chain of open quests: each one waits for the next.", { class: "dim" }), path);
  }
}

async function openRaid(route, visit) {
  if (route.name === "raids") {
    const root = card("Raids");
    root.classList.add("raids-screen");
    root.append(el("p", "A raid is a big formal proof with open quests: unfinished proofs and results taken on trust " +
      "(axioms). Every place above a quest rests on that open quest until the quest is closed; the board orders the " +
      "quests by how many places each one would turn into proved places. A raid with no open quest left is conquered.",
    { class: "lede" }));
    for (const [id, raid] of Object.entries(raids)) {
      const tile = el("article", null, { class: "raid-tile" });
      tile.append(el("p", "Raid · Lean 4 project", { class: "kicker" }), el("h2", raid.title), el("p", raid.about));
      const status = el("p", "Loading the raid map…", { role: "status", class: "dim" });
      const actions = el("p", null, { class: "proof-actions" });
      // A raid with a map is a layer of that map (design step 2); Masullo's route has its own board.
      actions.append(raid.map ? link("Open the raid on its map", raidLayerHash(id)) :
        link("Open the raid board", routeHash("raid", { world: id })));
      tile.append(status, actions);
      root.append(tile);
      raidMap(id).then(map => {
        if (visit === generation) status.replaceWith(...raidStats(map));
      }, error => {
        if (visit === generation) status.textContent = error.message;
      });
    }
    return;
  }
  const id = route.args.world;
  const raid = Object.hasOwn(raids, id) ? raids[id] : null;
  if (!raid) {
    card("Raid board").append("This world has no raid board. ", link("See raids", "#/raids"));
    return;
  }
  const root = card(raid.title);
  root.classList.add("raid-board");
  root.prepend(el("p", "Raid board", { class: "kicker" }));
  const nav = el("p", null, { class: "proof-actions" });
  nav.append(link("All raids", "#/raids"));
  if (raid.map) nav.append(link("See it on the map", routeHash("world", { id: raid.map })));
  const panel = document.createElement("div");
  panel.innerHTML = `<p class="lede"></p>
    <div class="raid-overview"></div>
    <p id="raid-scope" class="dim"></p>
    <h2 class="raid-quests-heading">Quests, most places proved first</h2>
    <p id="raid-summary" role="status">Loading quests…</p><ol aria-label="Quests by impact"></ol>
    <div class="raid-path"></div>`;
  panel.querySelector(".lede").textContent = raid.board ? `${raid.board} Closing a quest turns the places above it ` +
    "into proved places. “Working on it” marks are kept in this browser only." : raid.about;
  root.append(nav, panel);
  try {
    const map = await raidMap(id);
    if (visit !== generation) return;
    showRaid(panel, buildRaid(map), raid.source.href);
    if (raid.cards) linkRaidQuests(panel, id);
    fillRaidBoard(panel, map);
  } catch (error) {
    if (visit === generation) panel.querySelector("#raid-summary").textContent = error.message;
  }
}

// Start over (asked twice on the settings screen): clear the saved progress, keep the settings, and reload on the title
// screen, so the lesson guide and the raid marks read the cleared save afresh.
function startOver() {
  clearProgress();
  save.last = null;
  history.replaceState(null, "", "#/");
  location.reload();
}

function help(route) {
  const key = route.args.topic;
  const topic = Object.hasOwn(topics, key) ? topics[key] : null;
  if (topic) {
    const root = card(topic[0]);
    root.append(link("All help topics", "#/help"));
    root.insertAdjacentHTML("beforeend", topic[1]);
  } else {
    const root = card("Help");
    if (key) root.append("Help topic not found.");
    list(root, Object.entries(topics).map(([id, [label]]) => [label, routeHash("helpTopic", { topic: id })]));
  }
}

const future = {
};

function render() {
  let hash = location.hash || "#/";
  if (hash === renderedHash) return;
  const visit = ++generation;
  pending?.abort();
  pending = new AbortController();
  let previous = renderedRoute;
  let route = parseRoute(hash);
  if (route?.name === "lesson") {
    const restart = route.query.get("restart") === "1";
    const next = guide.start(route.args.id, restart);
    if (next) {
      if (restart) {
        unmount();
        previous = null;
      }
      if (restart || route.args.id === "3") {
        frame = null;
        guide.frameReady(null);
      }
      history.replaceState(null, "", next);
      hash = next;
      route = parseRoute(hash);
    }
  }
  // A raid with a map is a layer of that map (design step 2): #/raid/flt and #/raid/rh open the world with the
  // layer on. Masullo's route, without a world, keeps its board.
  const layered = route?.name === "raid" && raidRedirect(raids, route.args.world, route.query);
  if (layered) {
    hash = routeHash("world", { id: layered.world }, layered.query);
    history.replaceState(null, "", hash);
    route = parseRoute(hash);
  }
  renderedRoute = route;
  renderedHash = hash;
  remember(hash, route);
  showTrail();
  if (!isViewer(route)) {
    unmount();
    layer?.controller.abort();
    layer = null;
  }
  if (!isEncounter(route) && frame) {
    frame = null;
    guide.frameReady(null);
  }
  if (isViewer(route)) {
    guide.enter(route);
    return openViewer(route, previous);
  }
  if (isEncounter(route)) {
    openEncounter(previous);
    return guide.enter(route);
  }
  openScreen(route, visit);
  guide.enter(route);
}

function openScreen(route, visit) {
  switch (route?.name) {
    case "home": return home();
    case "learn": return hub("Learn", learn);
    case "mywork": return hub("My work", mywork);
    case "lessons": return guide.list(card("Lessons"));
    case "lesson": return card("Lesson").append(link("All lessons", "#/lessons"));
    case "raids":
    case "raid": return void openRaid(route, visit);
    case "stories": return void showStories(card("Aphorisms and frames"), { signal: pending.signal });
    case "lab": return void showLab(card("Aphorism lab"), { signal: pending.signal, query: route.query });
    case "claims": return void showClaims(card("Claims"), { signal: pending.signal });
    case "help":
    case "helpTopic": return help(route);
    case "quest": return void showQuest(card("Quest card"), route.args, { signal: pending.signal });
    case "workbench":
    case "workbenchItem": return void showWorkbench(card("Workbench"), route.args, { signal: pending.signal });
    case "journal": return void showJournal(card("Journal"), { signal: pending.signal });
    case "settings": {
      const root = card("Settings");
      showSettings(root, save.settings, () => {
        applyTheme();
        return writeSave(save);
      }, { startOver, resetSettings: settings => resetSettings(settings) });
      const line = el("p", "The console runs the game's own commands: help, go, find, facts, lab and others. ");
      const button = el("button", "Open the console", { type: "button" });
      button.onclick = () => gameConsole?.open(true);
      line.append(button, " (or press the key left of 1).");
      root.append(line);
      return;
    }
    default: {
      const entry = future[route?.name];
      if (entry) card(entry[0]).append(`Coming in ${entry[1]}.`);
      else card("Screen not found").append(link("Return to the main menu", "#/"));
    }
  }
}

applyTheme();
tools = createTools();
const gameConsole = mountConsole(document, {
  navigate: hash => { location.hash = hash; },
  back: () => history.back(),
  leave: href => { location.href = href; },
  site: () => {
    const site = document.querySelector('meta[name="mathrpg-site"]')?.content;
    return site ? new URL(site, location.href).href : null;
  },
  worlds: () => requestAtlas().then(atlas => [...atlas.regions].map(([id, region]) => [id, region.label])),
  where: () => trail(renderedRoute, trailLabels).map(part => part.label).join(" › "),
  facts: () => {
    const box = document.getElementById("map-facts-list");
    if (!box || !isViewer(renderedRoute)) return null;
    const terms = [...box.querySelectorAll("dt")];
    return terms.map(dt => [dt.textContent, dt.nextElementSibling?.textContent ?? ""]);
  },
  anatomy: place => {
    const panel = document.getElementById("info-anatomy");
    if (!panel?.anatomyLines || renderedRoute?.name !== "world") return null;
    return panel.anatomyLines(place);
  },
  camera: mode => {
    const button = document.getElementById(mode);
    if (!button || renderedRoute?.name !== "world") return false;
    if (button.getAttribute("aria-pressed") !== "true") button.click();
    return true;
  },
  draw: name => {
    const input = document.querySelector('input[aria-label="Draw distance"]');
    const index = ["near", "medium", "far", "unlimited"].indexOf(name);
    if (!input || input.closest("[hidden]") || !isViewer(renderedRoute) || index < 0) return false;
    input.value = String(index);
    input.dispatchEvent(new Event("input"));
    input.dispatchEvent(new Event("change"));
    return true;
  },
  atlasChoice: (label, value) => {
    const select = document.querySelector(`select[aria-label="${label}"]`);
    if (!select || select.hidden || renderedRoute?.name !== "atlas") return false;
    if (![...select.options].some(option => option.value === value)) return false;
    select.value = value;
    select.dispatchEvent(new Event("change"));
    return true;
  },
  view3d: on => {
    const button = document.querySelector(".atlas-view-toggle");
    if (!button || renderedRoute?.name !== "atlas") return false;
    if ((button.getAttribute("aria-pressed") === "true") !== on) button.click();
    return true;
  },
});
window.addEventListener("hashchange", render);
window.addEventListener("popstate", render);
render();
