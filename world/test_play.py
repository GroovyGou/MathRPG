"""Game shell routes, legacy addresses and workbench replay. Run with python3 -I -B world/test_play.py."""

from html.parser import HTMLParser
from pathlib import Path
import base64
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / "web/play"
sys.path.insert(0, str(ROOT / "server"))
from check import Quest, quests, rebuild, verdict


ROUTE_TEST = r'''
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { routes, menu, learn, mywork, settingsLink, playHash, playLabel, parseRoute, routeHash, viewerAddress, gameViewerHash,
  trail } from "./web/play/routes.js";
import { readSave, writeSave } from "./web/play/settings.js";
import { viewerParams } from "./web/world3d/app.js";
import { loadScene, layoutFor, colourFor, World } from "./web/world3d/scene.js";
import { buildRaid, gameRaidQuery, loadRaid, raidForWorld, raidLayer, raidMark, raidRedirect,
  viewerRaidQuery } from "./web/world3d/raid.js";
import { topics } from "./web/play/help.js";
import { loadAtlas, gatewayScene } from "./web/world3d/atlas.js";
import { isConditional, fogDensity } from "./web/world3d/scene.js";
import { lessons, ivtPlace, reciprocityGate, conditionalPlace, fltScene, fltQuest, trainingQuest } from "./web/play/lessons/steps.js";
import { guidedHash, readProgress, writeProgress } from "./web/play/lessons.js";

for (const [pattern, [name]] of Object.entries(routes)) {
  const path = pattern.replace(/:\w+/g, encodeURIComponent("a/b + δ?"));
  const hash = "#" + path + "?layout=compass&place=Set.Mem&tag=a&tag=b";
  const state = parseRoute(hash);
  assert.equal(state.name, name);
  assert.equal(routeHash(state.name, state.args, state.query), hash);
}
assert.equal(parseRoute("#/world/%zz"), null);
assert.equal(parseRoute("#/world/"), null);
assert.equal(parseRoute("#/bogus"), null);
console.log(`Route round trips passed (${Object.keys(routes).length} routes).`);
const menuVectors = JSON.parse(await readFile("web/play/test_vectors_play.json", "utf8")).menu;
const destinations = items => items.map(([label, hash]) => [label, parseRoute(hash)?.name]);
assert.deepEqual(destinations(menu), menuVectors.main);
assert.deepEqual(destinations([settingsLink])[0], menuVectors.settings);
assert.deepEqual(destinations(learn), menuVectors.learn);
assert.deepEqual(destinations(mywork), menuVectors.mywork);
for (const [, , about] of [...learn, ...mywork]) assert(about.length > 20 && about.endsWith("."));
assert(!menu.some(([, hash]) => hash.startsWith("#/raid")));
for (const [last, expected] of menuVectors.play) assert.equal(playHash(last), expected, String(last));
for (const [last, expected] of menuVectors.playLabel) assert.equal(playLabel(last, menuVectors.trail.labels), expected, String(last));
for (const hash of menuVectors.old) assert(parseRoute(hash), hash);
console.log(`Main menu (${menu.map(([label]) => label).join(", ")} and a settings cog), Learn (${learn.length}), ` +
  `My work (${mywork.length}), Play resume (${menuVectors.play.length}) and old routes (${menuVectors.old.length}) passed.`);
const trailVectors = menuVectors.trail;
assert.equal(trailVectors.labels.help.controls, topics.controls[0]);
const covered = new Set();
for (const [hash, expected] of trailVectors.routes) {
  const route = parseRoute(hash);
  if (route) covered.add(route.name);
  const parts = trail(route, trailVectors.labels);
  assert.deepEqual(parts.map(({ label, href }) => [label, href ?? null]), expected, hash);
  // Every part is a link to a real screen except the last, which is the current page.
  parts.forEach(({ href }, i) => i === parts.length - 1 ? assert.equal(href, undefined, hash) : assert(parseRoute(href), hash));
}
assert.deepEqual([...covered].sort(), Object.values(routes).map(([name]) => name).sort());
assert.deepEqual(trail(parseRoute("#/world/ivt")).map(({ label }) => label), ["Menu", "Atlas", "ivt"]);
assert.deepEqual(trail(parseRoute("#/raid/flt")).map(({ label }) => label), ["Menu", "Atlas", "flt", "Raid board"]);
console.log(`Location trail passed (${trailVectors.routes.length} addresses, all ${covered.size} routes).`);

// The raid layer (design step 2): the registry below mirrors shell.js (GameShell.test_raid_registry keeps them equal).
const layerBase = "https://example.invalid/web/world3d/";
const registry = Object.fromEntries(Object.entries(trailVectors.labels.raids).map(([id, raid]) =>
  [id, { ...raid, source: new URL(`../../rank/raid-${id}.json`, layerBase) }]));
// The Raid switch shows only in a world that is a raid's map.
assert.equal(raidForWorld(registry, "flt"), "flt");
assert.equal(raidForWorld(registry, "rh"), "rh");
for (const world of ["ivt", "reciprocity", "masullo", "../../topology/flt-world-3d.json", null]) {
  assert.equal(raidForWorld(registry, world), null, String(world));
}
// The address holds the layer: raid=1 (or the raid file's own address, as old links have it).
const query = text => new URLSearchParams(text);
assert.equal(raidLayer(registry, "flt", query("raid=1&place=X"), layerBase), "flt");
assert.equal(raidLayer(registry, "flt", query("raid=../../rank/raid-flt.json"), layerBase), "flt");
assert.equal(raidLayer(registry, "flt", query("raid=../../rank/raid-rh.json"), layerBase), null);
assert.equal(raidLayer(registry, "flt", query("place=X"), layerBase), null);
assert.equal(raidLayer(registry, "ivt", query("raid=1"), layerBase), null);
const viewerQuery = viewerRaidQuery(registry, "flt", query("layout=compass&raid=1&quest=Q"), layerBase);
assert.equal(viewerQuery.get("raid"), layerBase.replace("web/world3d/", "rank/raid-flt.json"));
assert.equal(viewerQuery.get("layout"), "compass");
assert.equal(gameRaidQuery(registry, "flt", viewerQuery, layerBase).toString(), "layout=compass&raid=1&quest=Q");
assert.equal(viewerRaidQuery(registry, "ivt", query("raid=1&place=Set"), layerBase).toString(), "place=Set");
assert.equal(viewerRaidQuery(registry, "flt", query("raid=../x.json"), layerBase).get("raid"), "../x.json");
// #/raid/flt and #/raid/rh open the world with the layer on (keeping a lesson); Masullo's route keeps its board.
for (const id of ["flt", "rh"]) {
  const next = raidRedirect(registry, id, parseRoute(`#/raid/${id}?lesson=5`).query);
  assert.equal(routeHash("world", { id: next.world }, next.query), `#/world/${id}?lesson=5&raid=1`);
  assert.equal(trail(parseRoute(routeHash("world", { id: next.world }, next.query)), trailVectors.labels).at(-1).label,
    "Raid board");
}
assert.equal(raidRedirect(registry, "masullo"), null);
assert.equal(raidRedirect(registry, "bogus"), null);
assert.equal(parseRoute("#/raid/masullo").name, "raid");
console.log("Raid layer addresses passed (switch only in raid worlds, raid=1 both ways, #/raid redirects, Masullo stands alone).");

const unavailable = () => { throw new Error("Storage disabled"); };
const denied = () => ({ getItem: unavailable, setItem: unavailable });
const defaults = { settings: { reducedMotion: false, quality: "auto", meter: false }, last: null };
assert.deepEqual(readSave(unavailable), defaults);
assert.deepEqual(readSave(denied), defaults);
assert.equal(writeSave(defaults, denied), false);
let raw;
const store = () => ({ getItem: () => raw, setItem: (key, value) => { raw = value; } });
const save = { settings: { reducedMotion: true, quality: "1x", meter: true }, last: "#/world/ivt?place=Set" };
assert.equal(writeSave(save, store), true);
assert.deepEqual(readSave(store), save);
raw = '{"settings":{"theme":"bad","quality":2,"meter":"false"}}';
assert.deepEqual(readSave(store), defaults);
console.log("Settings defaults, denied storage and saved preferences passed.");

const repo = new URL("./", import.meta.url);
const origin = "https://example.invalid";
globalThis.document = { baseURI: origin + "/web/world3d/" };
globalThis.location = { origin };
globalThis.fetch = async input => {
  const url = new URL(input);
  const file = url.protocol === "file:" ? url : new URL("." + url.pathname, repo);
  const content = await readFile(file, "utf8");
  return { ok: true, text: async () => content, json: async () => JSON.parse(content) };
};
const fixture = JSON.parse(await readFile("web/world3d/test_vectors_world3d.json", "utf8"));
for (const entry of fixture.legacyLinks) {
  const href = document.baseURI + entry.query;
  const { atlas, source, params } = viewerParams(href);
  assert.equal(atlas, entry.atlas ?? false);
  const mapped = viewerAddress(parseRoute(gameViewerHash(href)));
  assert.equal(mapped.searchParams.has("atlas"), atlas);
  if (atlas) continue;
  assert.equal(source, entry.scene);
  assert.equal(mapped.searchParams.get("scene"), source ?? "ivt");
  const scene = await loadScene(source);
  assert.equal(scene.root, entry.root);
  const world = new World(scene);
  if (entry.layout) assert.equal(layoutFor(world, params.get("layout")), entry.layout);
  if (entry.colour) assert.equal(colourFor(world, params.get("colour")), entry.colour);
  if (entry.place) {
    assert.equal(mapped.searchParams.get("place"), entry.place);
    assert(world.nodes.some(node => node.name === entry.place));
  }
  for (const key of ["selftest", "bench", "benchmark", "profile"]) {
    assert.equal(params.get(key), entry[key] ?? null);
    assert.equal(mapped.searchParams.get(key), entry[key] ?? null);
  }
}
console.log(`Legacy viewer addresses passed (${fixture.legacyLinks.length} vectors).`);
const raid = buildRaid(await loadRaid("../../rank/raid-flt.json"));
assert(raid.quests.length && raid.quests.every((quest, i) => !i || raid.quests[i-1].impact >= quest.impact));
console.log(`Standalone FLT raid data passed (${raid.quests.length} impact-ordered quests).`);
const rhRaid = buildRaid(await loadRaid("../../rank/raid-rh.json"));
assert.equal(rhRaid.quests.length, 0);
assert.equal(rhRaid.summary.land_share, 1);
const masulloRaid = buildRaid(await loadRaid("../../rank/raid-masullo.json"));
assert(masulloRaid.quests.length >= 1 && masulloRaid.quests.every(q => q.kind === "sorry"));
console.log(`RH (conquered) and Masullo (${masulloRaid.quests.length} quests) raid data passed.`);
// The atlas marks, in words: an open raid with its open quests, or Conquered.
const fltMap = await loadRaid("../../rank/raid-flt.json"), rhMap = await loadRaid("../../rank/raid-rh.json");
assert(!fltMap.finished && fltMap.summary.quests > 1);
assert.equal(raidMark(fltMap), `Open raid: ${fltMap.summary.quests} open quests`);
assert.equal(raidMark({ summary: { quests: 1 } }), "Open raid: 1 open quest");
assert.equal(raidMark(rhMap), "Conquered");
assert(rhMap.finished.axioms.length === 3);
console.log(`Atlas raid marks passed (FLT: ${raidMark(fltMap)}; RH: ${raidMark(rhMap)}).`);

const vectors = JSON.parse(await readFile("web/play/test_vectors_play.json", "utf8")).lessons;
const atlas = await loadAtlas();
const ivtScene = await loadScene("ivt");
const flt = await loadScene(fltScene);
const worlds = new Map([
  ["ivt", gatewayScene(ivtScene, "ivt", atlas)],
  [fltScene, flt],
  ["reciprocity", gatewayScene(await loadScene("reciprocity"), "reciprocity", atlas)],
]);
const places = (world, place) => worlds.get(world).nodes.find(n => (n.address ?? n.name) === place);
assert(places("ivt", ivtPlace));
assert.equal(places("ivt", reciprocityGate).gateway.to, "reciprocity");
assert(isConditional(places(fltScene, conditionalPlace)));
assert(flt.nodes.some(node => fogDensity(node) > 0));
assert(atlas.roads.some(road => road.a === "ivt" && road.b === "reciprocity" && road.playable));
assert(raid.quests.some(q => q.name === fltQuest.name));
const data = JSON.parse((await readFile("web/data.js", "utf8")).split("window.MATHRPG = ")[1].trim().slice(0, -1));
const square = data.encounters.find(enc => enc.id === "square");
assert.equal(square.certified.says, "δ = min(1, ε/5)");
const cards = JSON.parse(await readFile("topology/flt-quests.json", "utf8"));
assert(cards.quests.some(q => q.name === fltQuest.name && q.statement_lean));
assert.equal(lessons.length, 6);
const seen = new Set();
const sources = new Map();
for (const [index, lesson] of lessons.entries()) {
  assert(lesson.steps.length >= 3 && lesson.steps.length <= 8);
  for (const step of lesson.steps) {
    const route = parseRoute(guidedHash(step.page, index + 1));
    assert.equal(route.query.get("lesson"), String(index + 1));
    if (route.name === "world" && route.query.get("raid") === "1") {
      // The FLT raid layer: the board, then a quest card in its panel.
      assert.equal(index, 4);
      assert.equal(route.args.id, fltQuest.world);
      if (route.query.has("quest")) assert.equal(route.query.get("quest"), fltQuest.name);
    } else if (route.name === "world") {
      assert(worlds.has(route.args.id));
      if (route.query.has("place")) assert(places(route.args.id, route.query.get("place")));
    } else if (route.name === "encounter") {
      assert.equal(route.args.id, square.id);
    } else if (route.name === "quest" || route.name === "workbenchItem") {
      assert.deepEqual(route.args, index === 4 ? fltQuest : trainingQuest);
    }
    if (step.next) assert(parseRoute(step.next));
    assert(step.text);
    seen.add(step.target);
    const [path, ...markers] = vectors.targets[step.target];
    if (!sources.has(path)) sources.set(path, (await readFile(path, "utf8")).replace(/\\(["'])/g, "$1"));
    for (const marker of markers) assert(sources.get(path).includes(marker), `${step.target}: ${marker} missing from ${path}`);
  }
}
assert.deepEqual(seen, new Set(Object.keys(vectors.targets)));
console.log(`Lesson targets passed (${lessons.reduce((n, l) => n + l.steps.length, 0)} steps across six lessons).`);

const fresh = [0, 0, 0, 0, 0, 0];
const completed = [4, "skipped", 1, 0, 4, 4];
assert.deepEqual(readProgress(unavailable), fresh);
assert.deepEqual(readProgress(denied), fresh);
assert.equal(writeProgress(completed, unavailable), false);
assert.equal(writeProgress(completed, denied), false);
assert.equal(writeProgress(completed, store), true);
assert.deepEqual(readProgress(store), completed);
raw = '[null,"done",-1,99,1.5,4]';
assert.deepEqual(readProgress(store), [0, 0, 0, 0, 0, 4]);
console.log("Lesson progress round trip, invalid values and throwing storage passed.");
console.log(JSON.stringify({ files: Object.values(routes).map(([,file]) => file), topics }));
'''


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.urls = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"href", "src"} and value:
                self.urls.append(value)


def run_node(script, env=None):
    command = ["node", "--experimental-default-type=module", "--input-type=module", "--eval", script]
    run = subprocess.run(command, cwd=ROOT, env=env, text=True, encoding="utf-8", capture_output=True)
    if run.returncode and "bad option: --experimental-default-type" in run.stderr:
        # Newer Node detects ES module syntax in .js files by default.
        command.remove("--experimental-default-type=module")
        run = subprocess.run(command, cwd=ROOT, env=env, text=True, encoding="utf-8", capture_output=True)
    if run.returncode:
        raise AssertionError(run.stdout + run.stderr)
    return run.stdout


class GameShell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        *summaries, manifest = run_node(ROUTE_TEST).splitlines()
        for line in summaries:
            print(line, flush=True)
        cls.manifest = json.loads(manifest)

    def test_route_modules_exist(self):
        for path in self.manifest["files"]:
            with self.subTest(path=path):
                self.assertTrue((PLAY / path).is_file())
        for path in Links((PLAY / "index.html").read_text(encoding="utf-8")).urls:
            if path.startswith("./"):
                self.assertTrue((PLAY / path).is_file(), path)

    def test_shell_routes_have_screens(self):
        # Every route served by shell.js is handled in openScreen (or by the viewer and lesson code paths).
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        routes = (PLAY / "routes.js").read_text(encoding="utf-8")
        names = re.findall(r'"/[^"]*": \["(\w+)", "\./shell\.js"\]', routes)
        self.assertIn("learn", names)
        self.assertIn("mywork", names)
        for name in names:
            with self.subTest(route=name):
                self.assertIn(f'case "{name}":', shell)

    def test_title_screen_cog(self):
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        home = shell[shell.index("function home()"):shell.index("function hub(")]
        self.assertNotIn("Continue", home)
        self.assertIn('cog.setAttribute("aria-label", label)', home)
        self.assertIn('aria-hidden="true"', shell[shell.index("const cogIcon"):shell.index("function home()")])
        css = (PLAY / "shell.css").read_text(encoding="utf-8")
        self.assertIn(".settings-cog", css)
        self.assertIn(":focus-visible", css)

    def test_location_trail_markup(self):
        # Design step 4: one trail in place of the old link bar, drawn from trail() and redrawn when the viewer
        # rewrites the address.
        page = (PLAY / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("game-nav", page)
        self.assertRegex(page, r'<nav class="game-trail" aria-label="You are here"[^>]*>\s*<ol>')
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        self.assertIn('"aria-current": "page"', shell[shell.index("function showTrail()"):])
        viewer_address = shell[shell.index("function setViewerAddress("):shell.index("function openViewer(")]
        self.assertIn("showTrail();", viewer_address)
        self.assertIn("showTrail();", shell[shell.index("function render()"):])
        css = (PLAY / "shell.css").read_text(encoding="utf-8")
        self.assertIn("text-overflow: ellipsis", css[css.index(".game-trail"):])

    def test_viewer_buttons_in_the_game(self):
        # In the shell the viewer's Back and Atlas buttons give way to the trail; their keys stay in renderer.js,
        # and the standalone page (legacy) keeps the buttons.
        app = (ROOT / "web/world3d/app.js").read_text(encoding="utf-8")
        self.assertIn('if (!options.legacy) for (const id of ["back", "world-trail"])', app)
        self.assertIn('id="atlas-button" aria-keyshortcuts="M"', app)
        self.assertIn('id="back" aria-keyshortcuts="Backspace"', app)
        renderer = (ROOT / "web/world3d/renderer.js").read_text(encoding="utf-8")
        self.assertIn('if (key === "m") { e.preventDefault(); openAtlas(); return; }', renderer)
        self.assertIn('if (key === "backspace") { e.preventDefault(); back(); return; }', renderer)
        viewer_css = (PLAY / "viewer.css").read_text(encoding="utf-8")
        self.assertIn("#back.game-trail-replaced:not([data-lesson-target])", viewer_css)
        self.assertIn("#world-trail.game-trail-replaced:not(:has([data-lesson-target]))", viewer_css)

    def test_tools_drawer_has_two_tabs(self):
        # Design step 5: the drawer keeps Workbench and Journal; the "Go to" tab is gone.
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        tools = shell[shell.index("function createTools()"):shell.index("function openEncounter(")]
        tabs = re.search(r"for \(const \[id, label\] of (\[\[.*?\]\])\)", tools).group(1)
        self.assertEqual(json.loads(tabs), [["workbench", "Workbench"], ["journal", "Journal"]])
        fill = tools[tools.index("const fill = {"):tools.index("for (const [id, label]")]
        self.assertEqual(re.findall(r"^    (\w+)\(panel(?:, signal)?\)", fill, re.M), ["workbench", "journal"])
        self.assertNotIn("Go to", shell)
        self.assertIn("Object.keys(fill)", tools)   # arrow keys cycle over the two tabs

    def test_tools_drawer_reads_fresh_work_each_time(self):
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        tools = shell[shell.index("function createTools()"):shell.index("function openEncounter(")]
        self.assertNotIn("filled", tools)
        self.assertIn("showJournal(panel, { signal })", tools)
        select = tools[tools.index("function select(id)"):tools.index("function open(on")]
        self.assertIn("if (on) refill(other, panel);", select)
        self.assertIn("select(current() ?? \"workbench\");", tools)
        self.assertIn("controller?.abort();", tools[tools.index("function open(on"):])
        viewer = shell[shell.index("function openViewer("):shell.index("function createTools()")]
        self.assertIn("if (!wasViewer) tools.refresh();", viewer)

    def test_raid_registry(self):
        # The node tests use the raid registry of the trail vectors; it must match shell.js.
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        registry = shell[shell.index("const raids = {"):shell.index("let atlasRequest")]
        found = re.findall(r'^  (\w+): \{\n    title: "([^"]+)", source: new URL\("\.\./\.\./rank/raid-(\w+)\.json", '
                           r'import\.meta\.url\),?\s*map: (null|"\w+")', registry, re.M)
        vectors = json.loads((PLAY / "test_vectors_play.json").read_text(encoding="utf-8"))["menu"]["trail"]["labels"]["raids"]
        self.assertEqual({id: (title, None if world == "null" else world.strip('"')) for id, title, source, world in found
                          if self.assertEqual(id, source) is None},
                         {id: (raid["title"], raid["map"]) for id, raid in vectors.items()})

    def test_raid_layer_wiring(self):
        # Design step 2: the Raid switch beside View and Key, only in a world that is a raid's map; the address holds
        # the layer; #/raid/<id> with a map redirects before the screen is chosen; Esc closes the card, then the board,
        # and gives the focus back to the switch.
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        attach = shell[shell.index("function attachRaidLayer("):shell.index("function setRaidLayer(")]
        self.assertIn('id: "raid-toggle"', attach)
        self.assertIn('"aria-pressed": "false"', attach)
        self.assertIn('"aria-controls": "raid"', attach)
        self.assertIn('viewer.querySelector("#view-toggles")?.append(toggle)', attach)
        self.assertIn('event.key !== "Escape"', attach)
        self.assertIn("event.stopPropagation()", attach)
        sync = shell[shell.index("function syncRaidLayer()"):shell.index("function showRaidQuest(")]
        self.assertIn("const id = world && raidForWorld(raids, world);", sync)
        self.assertIn("toggle.hidden = !id;", sync)
        self.assertIn('raidFocus === "toggle"', sync)
        self.assertIn('setRaidLayer(false)', attach)
        set_layer = shell[shell.index("function setRaidLayer("):shell.index("function questHash(")]
        self.assertIn('raidFocus = on ? "panel" : "toggle";', set_layer)
        self.assertIn('query.set("raid", "1")', set_layer)
        render = shell[shell.index("function render()"):shell.index("function openScreen(")]
        self.assertLess(render.index("raidRedirect(raids, route.args.world, route.query)"), render.index("renderedRoute = route;"))
        self.assertIn("history.replaceState(null, \"\", hash)", render)
        quest = shell[shell.index("function showRaidQuest("):shell.index("function showAtlasRaids(")]
        self.assertIn("showPanelQuest(box", quest)
        self.assertIn("layer.flights.get(name)?.()", quest)
        viewer = shell[shell.index("function openViewer("):shell.index("// The raid layer (game-shell.md")]
        self.assertIn("getHref: () => viewerHref(renderedRoute).href", viewer)
        self.assertIn("address: address => new URL(gameHash(address), location.href)", viewer)
        self.assertIn("update(viewerHref(route).href)) return syncRaidLayer();", viewer)
        app = (ROOT / "web/world3d/app.js").read_text(encoding="utf-8")
        self.assertRegex(app, r'<section class="panel" id="raid" aria-labelledby="raid-title" hidden>')
        for marker in ('id="raid-close"', 'id="raid-board"', 'id="raid-card" hidden', 'class="raid-overview"',
                       'class="raid-path"', '<ol aria-label="Quests by impact"></ol>'):
            self.assertIn(marker, app)
        css = (PLAY / "viewer.css").read_text(encoding="utf-8")
        self.assertIn("#raid.raid-layer {", css)

    def test_atlas_raid_marks(self):
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        marks = shell[shell.index("function showAtlasRaids("):]
        self.assertIn('"aria-label": "Raids"', marks)
        self.assertIn('link("Raids", "#/raids")', marks)
        self.assertIn("mark.textContent = raidMark(map);", marks)
        self.assertIn('if (route.name === "atlas") showAtlasRaids(viewer);', shell)
        raids = shell[shell.index("async function openRaid("):shell.index("function help(")]
        self.assertIn('link("Open the raid on its map", raidLayerHash(id))', raids)

    def test_help_links_resolve(self):
        topics = self.manifest["topics"]
        self.assertEqual(set(topics), {"game", "words", "controls", "symbols", "kinds", "fog", "gateways", "layouts",
                                       "workbench", "runs", "sources"})
        links = [url for _, body in topics.values() for url in Links(body).urls]
        self.assertIn("../../THIRD_PARTY.md", links)
        self.assertIn("../../topology/atlas.json", links)
        self.assertIn("../../docs/how-the-game-works.md", links)
        for url in links:
            with self.subTest(url=url):
                self.assertTrue((PLAY / unquote(urlsplit(url).path)).is_file())


DOM_REPLAY = r'''
// This DOM shim replays editing on the textarea, the only editable code element.
class Node {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
    this.dataset = {};
    this.style = {};
    this.events = {};
    this.classList = { add: value => { this.attrs.class = [this.attrs.class, value].filter(Boolean).join(" "); } };
    this.value = "";
    this.selectionStart = this.selectionEnd = this.scrollLeft = this.scrollTop = 0;
  }
  get parentNode() { return this.parent; }
  get isConnected() { return this.parent?.isConnected ?? true; }
  get tagName() { return this.tag.toUpperCase(); }
  get textContent() { return this.children.map(child => typeof child === "string" ? child : child.textContent).join(""); }
  set textContent(text) { this.replaceChildren(String(text)); }
  get childElementCount() { return this.children.filter(child => child instanceof Node).length; }
  get nextElementSibling() {
    const siblings = this.parent.children.filter(child => child instanceof Node);
    return siblings[siblings.indexOf(this) + 1];
  }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  getAttribute(key) { return this.attrs[key] ?? null; }
  removeAttribute(key) { delete this.attrs[key]; }
  click() { this.fire("click"); }
  matches(selector) {
    if (selector.startsWith("#")) return this.attrs.id === selector.slice(1);
    if (selector.startsWith(".")) return this.attrs.class?.split(" ").includes(selector.slice(1));
    if (selector === "[hidden]") return Boolean(this.hidden);
    if (selector === '[data-role="prover"]') return this.attrs["data-role"] === "prover";
    if (selector === "[data-lesson-destination]") return Object.hasOwn(this.attrs, "data-lesson-destination");
    if (selector.startsWith("a[href=")) return this.tag === "a" && this.attrs.href === JSON.parse(selector.slice(7, -1));
    return this.tag === selector;
  }
  closest(selector) { return this.matches(selector) ? this : this.parent?.closest(selector); }
  prepend(...children) {
    for (const child of children) child.parent = this;
    this.children.unshift(...children);
  }
  append(...children) {
    for (const child of children) {
      if (child instanceof Node) child.parent = this;
      this.children.push(child);
    }
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  remove() { this.parent.children = this.parent.children.filter(child => child !== this); }
  replaceWith(node) {
    const index = this.parent.children.indexOf(this);
    this.parent.children[index] = node;
    node.parent = this.parent;
    this.parent = null;
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0];
  }
  querySelectorAll(selector) {
    const matches = (node, value) => {
      const direct = value.lastIndexOf(" > ");
      if (direct !== -1) return node.matches(value.slice(direct + 3)) &&
        node.parent && matches(node.parent, value.slice(0, direct));
      const space = value.lastIndexOf(" ");
      if (space !== -1) return node.matches(value.slice(space + 1)) &&
        node.parent?.closest(value.slice(0, space));
      return node.matches(value);
    };
    return [...this.walk()].slice(1).filter(node => matches(node, selector));
  }
  addEventListener(type, fn, { signal } = {}) {
    const listeners = this.events[type] ??= [];
    listeners.push(fn);
    signal?.addEventListener("abort", () => listeners.splice(listeners.indexOf(fn), 1), { once: true });
  }
  fire(type, args = {}) {
    const event = { preventDefault() { this.defaultPrevented = true; }, ...args };
    for (const fn of [...this.events[type] ?? []]) fn(event);
    return event;
  }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  setRangeText(text, a, b) {
    this.value = this.value.slice(0, a) + text + this.value.slice(b);
    this.setSelectionRange(a + text.length, a + text.length);
  }
  *walk() {
    yield this;
    for (const child of this.children) if (child instanceof Node) yield* child.walk();
  }
}
const doc = new Node("document");
globalThis.document = {
  head: doc,
  baseURI: "https://example.invalid/web/play/",
  getElementById: id => [...doc.walk()].find(node => node.attrs.id === id),
  createElement: tag => new Node(tag),
};
const drafts = new Map();
globalThis.localStorage = { getItem: name => drafts.get(name), setItem: (name, value) => drafts.set(name, value) };
const makeRoot = () => { const root = new Node("section"); doc.append(root); return root; };
const get = (root, predicate) => [...root.walk()].find(predicate);
const waitFor = async predicate => {
  for (let i = 0; i < 20; i++) {
    if (predicate()) return;
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.fail("Expected replay state did not appear");
};
const observers = new Set();
globalThis.MutationObserver = class {
  constructor(callback) { this.callback = callback; }
  observe() { observers.add(this); }
  disconnect() { observers.delete(this); }
};
const flush = () => { for (const observer of [...observers]) observer.callback(); };

'''


WORKBENCH_TEST = r'''
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { performance } from "node:perf_hooks";
import { parseRoute } from "./web/play/routes.js";
import { showQuest, renderQuest, linkRaidQuests, showPanelQuest } from "./web/play/quest.js";
import { buildRaid, showRaid, linkLayerQuests } from "./web/world3d/raid.js";
import { routeHash } from "./web/play/routes.js";
import { showWorkbench } from "./web/play/workbench/index.js";
import { showJournal } from "./web/play/journal.js";
import { position, splitSource, scanLean, abbreviation } from "./web/play/workbench/lean.js";

const vector = JSON.parse(await readFile("web/play/test_vectors_play.json", "utf8"));
const training = vector.training;
const records = JSON.parse(process.env.MATHRPG_TRAINING_REPLAY);
const quest = records.find(q => q.name === training.name);
const args = { world: quest.world, name: quest.name };
const key = quest.world + "/" + quest.name;
const cards = JSON.parse(await readFile("topology/flt-quests.json", "utf8"));
const board = JSON.parse(await readFile("rank/raid-flt.json", "utf8"));
const sourceURL = new URL("./topology/flt-quests.json", import.meta.url);
const span = splitSource(quest);
assert.equal(span.before + span.proof + span.after, quest.source);
assert(span.before.endsWith(quest.statement_lean + " "));
assert(span.after.includes("end MathRPG.Training"));
for (const rec of records) {
  const { before, proof, after } = splitSource(rec);
  assert(before.endsWith(rec.statement_lean + " "));
  assert.equal(before + proof + after, rec.source);
}
assert.throws(() => splitSource({ ...quest, statement_lean: "theorem missing :" }), /proof span/);
assert.deepEqual(position("a\n😀b"), { line: 2, column: 2 });
const caseSplit = splitSource({ source: "def f : Nat → Nat -- branch\n| n => n -- preserve\nend X",
  statement_lean: "def f : Nat → Nat", proof_lean: "| n => n", line_start: 1, line_end: 2 });
assert.equal(caseSplit.after, " -- preserve\nend X");
const sample = scanLean('by (sorry) /- (- /- nested -/ ) -/ "[)]" -- sorry');
assert.deepEqual(sample.tokens.map(t => t.kind), ["keyword", "sorry", "comment", "string", "comment"]);
assert.equal(sample.pairs.get(3), 9);
for (const [name, symbol] of Object.entries(vector.symbols)) {
  assert.deepEqual(abbreviation("  \\" + name, name.length + 3, name.length + 3), { start: 2, text: symbol });
}
assert.equal(abbreviation("\\\\to", 4, 4), null);
assert.equal(abbreviation("\\to", 1, 3), null);
console.log("Proof spans, Unicode cursor coordinates, Lean colouring, brackets and symbol table passed.");

''' + DOM_REPLAY + r'''

const submissions = [];
const jobs = new Map();
const mediaJobs = new Map();
let saved;
const response = (code, payload) => ({
  ok: code < 400, status: code, json: async () => ({ api: "play-api-1", ...payload }),
});
globalThis.fetch = async (url, options) => {
  if (url.href === sourceURL.href) return response(200, cards);
  if (url === "/api/quests") return response(200, { quests: records.map(({ source, ...publicQuest }) => publicQuest) });
  if (url.startsWith("/api/quest/")) {
    const rec = records.find(q => q.world + "/" + q.name === decodeURIComponent(url.slice("/api/quest/".length)));
    return rec ? response(200, rec) : response(404, { error: "no_such_quest", detail: "Quest not found." });
  }
  if (url === "/api/check") {
    assert.equal(options.method, "POST");
    assert.equal(options.headers["Content-Type"], "application/json");
    const payload = JSON.parse(options.body);
    assert.deepEqual(Object.keys(payload).sort(), ["cursor", "proof", "quest"]);
    assert.equal(payload.quest, key);
    submissions.push(payload);
    if (payload.proof === "refused") return response(429, { error: "queue_full", detail: "too many jobs are waiting" });
    const job = "training-" + submissions.length;
    jobs.set(job, { payload, polls: 0 });
    return response(202, { job, position: 2 });
  }
  if (url === "/api/notes/render" || url === "/api/video") {
    const payload = JSON.parse(options.body);
    assert.equal(payload.quest, key);
    const kind = url === "/api/video" ? "video" : "notes";
    const job = kind + "-" + (mediaJobs.size + 1);
    mediaJobs.set(job, { kind, payload, polls: 0 });
    return response(202, { job, position: 2 });
  }
  if (url.startsWith("/api/media/") || url.startsWith("/api/journal/file/")) {
    const path = url.split("?")[0];
    const type = path.endsWith(".svg") ? "image/svg+xml" : path.endsWith(".mp4") ? "video/mp4" : "application/pdf";
    return response(200, { type, base64: "dGVzdA==" });
  }
  if (url === "/api/save") {
    saved = JSON.parse(options.body);
    return response(200, { writeup_pdf: "proof.pdf" });
  }
  if (url === "/api/journal") return response(200, vector.journal);
  const job = url.slice("/api/job/".length);
  assert.equal(url, "/api/job/" + job);
  if (mediaJobs.has(job)) {
    const entry = mediaJobs.get(job);
    const base = { job, kind: entry.kind, messages: [] };
    if (entry.polls++ === 0) return response(200, { ...base, state: "queued", position: 1 });
    if (entry.polls === 2) return response(200, { ...base, state: "running" });
    if (entry.payload.tex === "$") {
      return response(200, { ...base, state: "failed", detail: "TeX failed.",
        messages: [{ line: 2, text: "Missing $ inserted." }] });
    }
    const files = entry.kind === "notes" ? [
      { name: "page-01.svg", type: "image/svg+xml" }, { name: "page-02.svg", type: "image/svg+xml" },
    ] : [{ name: "scene.mp4", type: "video/mp4" }];
    return response(200, { ...base, state: "done", files });
  }
  const entry = jobs.get(job);
  assert(entry);
  const base = { job, quest: key, kind: "check", state: "queued", position: 1, messages: [],
    goal: null, verdict: null, seconds: null, limit: null };
  if (entry.polls++ === 0) return response(200, base);
  if (entry.polls === 2) return response(200, { ...base, state: "running", position: 0 });
  if (entry.payload.proof === "time") {
    return response(200, { ...base, state: "failed", limit: "time", position: 0 });
  }
  const accepted = entry.payload.proof === training.proof;
  assert(accepted || entry.payload.proof === "sorry");
  const result = { ...base, state: "done", position: 0, seconds: 0.1,
    messages: accepted ? [] : [training.message], goal: accepted ? training.goal : null,
    verdict: accepted ? training.accepted : training.rejected };
  return response(200, result);
};

assert.deepEqual(board.quests.map(q => q.name).sort(), cards.quests.map(q => q.name).sort());
const raid = makeRoot();
for (const id of ["raid-summary", "raid-scope"]) {
  const label = new Node("p");
  label.setAttribute("id", id);
  raid.append(label);
}
raid.append(new Node("ol"));
showRaid(raid, buildRaid(board), "../../rank/raid-flt.json");
linkRaidQuests(raid, "flt");
const raidLinks = [...raid.walk()].filter(n => n.tag === "a");
assert.equal(raidLinks.length, board.quests.length);
for (const entry of raidLinks) {
  const root = makeRoot();
  const flt = { world: "flt", name: entry.textContent };
  const route = parseRoute(entry.attrs.href);
  assert.equal(route.name, "quest");
  assert.deepEqual(route.args, flt);
  await showQuest(root, route.args);
  const card = cards.quests.find(q => q.name === flt.name);
  assert(root.textContent.includes(card.statement_lean));
  for (const place of card.may_use) assert(root.textContent.includes(place.name));
  for (const name of card.unlocks.waiting_quests) assert(root.textContent.includes(name));
  if (card.blueprint) assert(root.textContent.includes(card.blueprint.latex));
  assert(root.textContent.includes(cards.upstream_note));
  assert.equal(get(root, n => n.textContent.startsWith(card.file + ", line") && n.tag === "a").attrs.href,
    card.project.file_url);
  assert.equal(get(root, n => n.textContent === "Project issues" && n.tag === "a").attrs.href, card.project.issues_url);
  assert.deepEqual(parseRoute(get(root, n => n.textContent === "Show on the map" && n.tag === "a").attrs.href)
    .query.get("place"), flt.name);
  assert.deepEqual(parseRoute(get(root, n => n.textContent === "Open in the workbench" && n.tag === "a").attrs.href)
    .args, flt);
}
// The raid layer (design step 2): the board's quest names become links that open the card in the panel, and the
// board's own "select on the map" action is kept to fly the map to the quest.
const layerPanel = makeRoot();
for (const id of ["raid-summary", "raid-scope"]) {
  const label = new Node("p");
  label.setAttribute("id", id);
  layerPanel.append(label);
}
layerPanel.append(new Node("ol"));
const layerRaid = buildRaid(board);
const inScene = { ...layerRaid, quests: layerRaid.quests.map((quest, id) => ({ ...quest, id: id % 2 ? undefined : id })) };
const flown = [];
showRaid(layerPanel, inScene, "../../rank/raid-flt.json", id => flown.push(id));
const panelHash = name => routeHash("world", { id: "flt" }, new URLSearchParams({ raid: "1", quest: name }));
const flights = linkLayerQuests(layerPanel, panelHash);
const layerLinks = [...layerPanel.walk()].filter(n => n.tag === "a");
assert.equal(layerLinks.length, board.quests.length);
assert.equal(flights.size, board.quests.length);
for (const [index, anchor] of layerLinks.entries()) {
  const name = anchor.attrs["data-quest"];
  assert.equal(anchor.textContent, name);
  const target = parseRoute(anchor.attrs.href);
  assert.deepEqual([target.name, target.args.id, target.query.get("raid"), target.query.get("quest")],
    ["world", "flt", "1", name]);
  const fly = flights.get(name);
  if (index % 2) assert.equal(fly, null);   // outside this scene: the card opens, the map stays
  else {
    fly();
    assert.equal(flown.at(-1), index);
  }
}
assert.equal(linkLayerQuests(layerPanel, panelHash).size, 0);   // drawn once: links are not linked again
assert(layerPanel.textContent.includes("working on it"));
const fltCard = cards.quests.find(q => q.name === "FLT.Bosses.B4_proof");
const panelCard = makeRoot();
await showPanelQuest(panelCard, { world: "flt", name: fltCard.name }, { boardHref: "#/world/flt?raid=1" });
assert(panelCard.textContent.includes(fltCard.statement_lean));
assert.equal(get(panelCard, n => n.tag === "h3").textContent, fltCard.name);
assert(get(panelCard, n => n.tag === "h4" && n.textContent === "Lean statement"));
assert(!get(panelCard, n => n.tag === "h2"));
assert.equal(get(panelCard, n => n.tag === "a" && n.textContent === "Back to the board").attrs.href, "#/world/flt?raid=1");
assert.deepEqual(parseRoute(get(panelCard, n => n.tag === "a" && n.textContent === "Open in the workbench").attrs.href)
  .args, { world: "flt", name: fltCard.name });
assert(!get(panelCard, n => n.textContent === "Show on the map" && n.tag === "a"));
assert(get(panelCard, n => n.attrs.class?.includes("quest-screen") && n.querySelector("section > pre")));
console.log(`Raid layer panel replay passed (${layerLinks.length} quest links, ${flown.length} map flights, card in the panel).`);

const readable = makeRoot();
renderQuest(readable, { world: "flt", name: "demo" }, {
  name: "demo", readable: { round_trip: "ok", statement: "Readable test statement" },
});
assert(readable.textContent.includes("Readable test statement"));
console.log(`Quest card replay passed (${board.quests.length} FLT quests, pinned links and screen destinations).`);

const picker = makeRoot();
await showWorkbench(picker);
assert.deepEqual(parseRoute(get(picker, n => n.tag === "a" && n.textContent.startsWith(quest.name)).attrs.href).args, args);
// The tool menu: Lean, Notes, Video or All, on the front page's scratch tools and on a quest's workbench.
const toolButtons = container => [...container.walk()].filter(n => n.tag === "button" && n.attrs["data-tool"]);
const toolPanes = container => Object.fromEntries(toolButtons(container).filter(n => n.attrs["data-tool"] !== "all")
  .map(n => [n.attrs["data-tool"], get(container, m => m.attrs.id === n.attrs["aria-controls"])]));
const menuState = container => toolButtons(container).map(n => [n.textContent, n.attrs["aria-pressed"]]);
const allPressed = [["Lean", "false"], ["Notes (LaTeX)", "false"], ["Video (Manim)", "false"], ["All", "true"]];
assert.deepEqual(menuState(picker), allPressed);
assert.equal(get(picker, n => n.attrs.role === "group").attrs["aria-label"], "Workbench tools");
assert.deepEqual(Object.values(toolPanes(picker)).map(n => n.attrs.class.split(" ")[0]),
  ["scratch-lean", "workbench-notes", "workbench-video"]);
assert(picker.textContent.includes("one continuous page") && picker.textContent.includes("at most 20 pages"));
assert(picker.textContent.includes("A video is a picture, not a proof."));
const card = makeRoot();
await showQuest(card, args);
const workbenchRoute = parseRoute(get(card, n => n.tag === "a" && n.textContent === "Open in the workbench").attrs.href);
const root = makeRoot();
const statuses = [];
const pause = async () => statuses.push(...[...root.walk()].filter(n => n.attrs.role === "status").map(n => n.textContent));
const visit = new AbortController();
await showWorkbench(root, workbenchRoute.args, { pause, signal: visit.signal });
const input = get(root, n => n.attrs.id === "lean-proof");
assert.deepEqual(menuState(root), allPressed);
const panes = toolPanes(root);
assert.deepEqual(Object.values(panes).map(n => n.attrs.class.split(" ")[0]),
  ["workbench-grid", "workbench-notes", "workbench-video"]);
assert(root.textContent.includes("A video is a picture, not a proof."));
// Choosing a tool hides the other panes (their editors stay), remembers it for the tab and writes it to the address.
const tabStore = new Map();
globalThis.sessionStorage = { getItem: name => tabStore.get(name) ?? null, setItem: (name, value) => tabStore.set(name, value) };
globalThis.location = { hash: routeHash("workbenchItem", args) };
globalThis.history = { state: null, replaceState(state, title, hash) { globalThis.location.hash = hash; } };
for (const button of toolButtons(root)) {
  const tool = button.attrs["data-tool"];
  button.click();
  assert.deepEqual(toolButtons(root).filter(n => n.attrs["aria-pressed"] === "true"), [button]);
  for (const [name, pane] of Object.entries(panes)) assert.equal(Boolean(pane.hidden), tool !== "all" && tool !== name);
  assert.equal(get(root, n => n.attrs.id === "lean-proof"), input);
  assert.equal(tabStore.get("mathrpg:workbench:tool"), tool);
  const address = parseRoute(globalThis.location.hash);
  assert.deepEqual([address.name, address.args, address.query.get("tool")],
    ["workbenchItem", args, tool === "all" ? null : tool]);
}
tabStore.set("mathrpg:workbench:tool", "notes");
const remembered = makeRoot();
await showWorkbench(remembered, args);
assert.deepEqual(menuState(remembered).filter(([, pressed]) => pressed === "true"), [["Notes (LaTeX)", "true"]]);
assert(toolPanes(remembered).lean.hidden && toolPanes(remembered).video.hidden && !toolPanes(remembered).notes.hidden);
globalThis.location.hash = routeHash("workbench", {}, new URLSearchParams({ tool: "video" }));
const addressed = makeRoot();
await showWorkbench(addressed);
assert.deepEqual(menuState(addressed).filter(([, pressed]) => pressed === "true"), [["Video (Manim)", "true"]]);
globalThis.sessionStorage = { getItem() { throw new Error("storage denied"); }, setItem() { throw new Error("storage denied"); } };
globalThis.location.hash = "#/workbench";
const denied = makeRoot();
await showWorkbench(denied);
assert.deepEqual(menuState(denied), allPressed);
toolButtons(denied)[0].click();
assert(toolPanes(denied).notes.hidden && !toolPanes(denied).lean.hidden);
delete globalThis.sessionStorage;
delete globalThis.location;
delete globalThis.history;
console.log("Workbench tool menu passed (each tool alone, All, tab memory, address ?tool=, storage denied).");
const notes = get(root, n => n.attrs.id === "proof-notes");
const codeBlocks = [...root.walk()].filter(n => n.attrs.class === "lean-locked").map(n => get(n, n => n.tag === "pre"));
assert.deepEqual(codeBlocks.map(n => n.textContent), [span.before, span.after]);
assert.deepEqual([...root.walk()].filter(n => n.tag === "textarea").map(n => n.attrs.id), ["lean-proof", "proof-notes"]);
assert(![...root.walk()].some(n => Object.hasOwn(n.attrs, "contenteditable")));
const edit = (value, caret = value.length, inputType = "insertText") => {
  input.value = value;
  input.setSelectionRange(caret, caret);
  input.fire("input", { inputType });
  assert.deepEqual(codeBlocks.map(n => n.textContent), [span.before, span.after]);
};
edit("sorryx", 6, "insertText");
edit("by sorry", 8, "insertFromPaste");
edit("", 0, "deleteByCut");
edit("sorry", 5, "historyUndo");
console.log("Locked statement and surrounding file passed typing, paste, cut and undo replay.");

edit("  \\forall");
assert(input.fire("keydown", { key: " " }).defaultPrevented);
assert.equal(input.value, "  ∀ ");
assert(!input.fire("keydown", { key: "Tab" }).defaultPrevented);
const checkButton = get(root, n => n.tag === "button" && n.textContent === "Check");
const keyboardCheck = () => assert(input.fire("keydown", { key: "Enter", ctrlKey: true }).defaultPrevented);
const finished = () => checkButton.attrs["aria-disabled"] === "false";
edit("sorry");
keyboardCheck();
await waitFor(finished);
assert(root.textContent.includes(training.message.text));
assert([...root.walk()].some(n => n.dataset.severity === "warning" && n.textContent === training.message.line + " !"));
assert(root.textContent.includes("AcceptedNo"));

const start = performance.now();
edit(training.proof, training.proof.indexOf("constructor"));
keyboardCheck();
await waitFor(finished);
assert.deepEqual(submissions.at(-1), { quest: key, proof: training.proof, cursor: training.cursor });
assert(root.textContent.includes(training.goal));
for (const text of ["CompilesYes", "No sorryYes", "AxiomsStandard", "Statement unchangedYes", "AcceptedYes"]) {
  assert(root.textContent.includes(text));
}
assert(statuses.includes("Queued · 1 ahead"));
assert(statuses.includes("Lean is checking the proof…"));
assert(![...root.walk()].some(n => n.dataset.severity === "warning"));
console.log(`Keyboard-only training replay passed (messages, cursor goal, queue and accepted verdict, ${(performance.now() - start).toFixed(1)} ms replay).`);

const mediaStart = performance.now();
const findButton = (container, label) => get(container, n => n.tag === "button" && n.textContent === label);
const typeset = findButton(root, "Typeset notes");
const renderVideo = findButton(root, "Render video");
const saveButton = findButton(root, "Save proof");
const category = get(root, n => n.attrs.id === "run-category");
assert(saveButton.disabled);
category.value = "human";
category.fire("change");
assert(!saveButton.disabled);
notes.value = "$";
notes.fire("input");
typeset.click();
assert(typeset.disabled && renderVideo.disabled && saveButton.disabled);
await waitFor(() => !typeset.disabled);
assert(root.textContent.includes("Line 2 · Missing $ inserted."));
notes.value = "The mean is $\\frac{a+b}{2}$.";
notes.fire("input");
typeset.click();
await waitFor(() => !typeset.disabled);
assert.equal([...root.walk()].filter(n => n.tag === "img").length, 2);
assert(statuses.includes("Rendering…"));

const sceneSelect = get(root, n => n.tag === "select" && n.value === "card");
assert.deepEqual(sceneSelect.children.map(n => n.textContent),
  ["Card scene of this quest", "Replay of my proof steps", "My argument"]);
for (const mode of ["card", "replay"]) {
  sceneSelect.value = mode;
  sceneSelect.fire("change");
  renderVideo.click();
  await waitFor(() => !renderVideo.disabled);
  assert.equal([...mediaJobs.values()].at(-1).payload.mode, mode);
}
sceneSelect.value = "argument";
sceneSelect.fire("change");
const [expression, caption] = [...get(root, n => n.tag === "fieldset").walk()].filter(n => n.tag === "input");
expression.value = "x+1";
caption.value = "Start";
renderVideo.click();
await waitFor(() => !renderVideo.disabled);
assert.deepEqual([...mediaJobs.values()].at(-1).payload.spec.steps,
  [{ tex: "x+1", caption: "Start", transform: { kind: "write" } }]);
assert.equal([...root.walk()].filter(n => n.tag === "video").length, 3);
saveButton.click();
await waitFor(() => root.textContent.includes("Proof saved."));
assert.deepEqual(saved, { quest: key, category: "human", check_job: "training-2", notes: notes.value,
  media_jobs: ["notes-2", "video-3", "video-4", "video-5"] });
assert.equal(get(root, n => n.tag === "a" && n.textContent === "Open journal").attrs.href, "#/journal");

const journal = makeRoot();
await showJournal(journal, { signal: visit.signal });
for (const label of ["FLT.Bosses.B4_proof", "AI-assisted", "2026-11-24T01:02:03Z", "Lean proof",
  "Write-up PDF", "Demo", "Video 1", "Typeset notes PDF"]) assert(journal.textContent.includes(label));
const map = parseRoute(get(journal, n => n.tag === "a" && n.textContent === "Show on the map").attrs.href);
assert.equal(map.args.id, "flt");
assert.equal(map.query.get("place"), "FLT.Bosses.B4_proof");
findButton(journal, "Verify demo").click();
await waitFor(() => journal.textContent.includes("contribution log verified"));
findButton(journal, "Write-up PDF").click();
await waitFor(() => Boolean(get(journal, n => n.tag === "a" && n.textContent === "Download Write-up PDF")));
findButton(journal, "Video 1").click();
await waitFor(() => Boolean(get(journal, n => n.tag === "video")));
console.log(`Notes pages, TeX errors, three scene choices, save, journal files, demo verification and map passed (${(performance.now() - mediaStart).toFixed(1)} ms replay).`);

notes.value = "\\frac{a+b}{2}";
notes.fire("input");
const reopened = makeRoot();
await showWorkbench(reopened, args);
assert.equal(get(reopened, n => n.attrs.id === "lean-proof").value, training.proof);
assert.equal(get(reopened, n => n.attrs.id === "proof-notes").value, notes.value);
Object.defineProperty(globalThis, "localStorage", { get() { throw new Error("storage denied"); } });
edit("refused");
assert(root.textContent.includes("Draft storage is unavailable"));
assert(!root.textContent.includes("AcceptedYes"));
keyboardCheck();
await waitFor(finished);
assert(root.textContent.includes("too many jobs are waiting"));
edit("time");
keyboardCheck();
await waitFor(finished);
assert(root.textContent.includes("Lean reached its time limit."));
visit.abort();
console.log("Draft restoration, storage denial, stale verdict removal, provider refusal and timeout passed.");
'''

LESSON_PROOF_TEST = r'''
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";
import { learn, parseRoute } from "./web/play/routes.js";
import { createLessonGuide, guidedHash, readProgress } from "./web/play/lessons.js";
import { lessons } from "./web/play/lessons/steps.js";
import { showQuest } from "./web/play/quest.js";
import { showWorkbench } from "./web/play/workbench/index.js";
''' + DOM_REPLAY + r'''
const { quest, proof, verdict, provider } = JSON.parse(process.env.MATHRPG_LESSON_PROOF);
const lessonMenu = learn.find(([label]) => label === "Lessons")[1];
const screen = makeRoot(), panel = makeRoot(), list = makeRoot();
let address = lessonMenu, submitted;
const guide = createLessonGuide(panel, screen, hash => { address = hash; });
guide.enter(parseRoute(address));
guide.list(list);
const entryLinks = list.querySelectorAll("a");
assert.deepEqual(entryLinks.map(n => n.attrs.href), [1, 2, 3, 4, 5, 6].map(n => "#/lesson/" + n));
const button = (root, text) => get(root, n => n.tag === "button" && n.textContent === text);
const enter = hash => { address = hash; guide.enter(parseRoute(hash)); return parseRoute(hash).args; };
const show = (tag, attrs = {}) => {
  const node = new Node(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  screen.append(node);
  return node;
};
const displayed = (step, node) => {
  const lookup = screen.querySelectorAll.bind(screen);
  screen.querySelectorAll = selector => selector === step.target ? [node] : lookup(selector);
  flush();
  assert(Object.hasOwn(node.attrs, "data-lesson-target"));
};
const readTarget = (step, node) => {
  displayed(step, node);
  button(panel, "Continue").onclick();
};
const finished = id => assert.equal(readProgress()[id - 1], lessons[id - 1].steps.length);

enter(guide.start("1"));
button(panel, "Skip lesson").onclick();
assert.equal(address, lessonMenu);
assert.equal(readProgress()[0], "skipped");
enter(guide.start("1", true));
assert.equal(readProgress()[0], 0);
const roam = show("button", { id: "roam" }), canvas = show("canvas", { id: "view" });
const places = show("select", { id: "places" }), inspect = show("button", { id: "inspect" });
const selection = show("section", { id: "selection" });
const baseLookup = screen.querySelectorAll.bind(screen);
screen.querySelectorAll = selector => {
  if (selector === '#roam[aria-pressed="true"]') return roam.attrs["aria-pressed"] === "true" ? [roam] : [];
  if (selector === "#selection:not([hidden]) h2") return selection.querySelectorAll("h2");
  return baseLookup(selector);
};
flush();
assert(Object.hasOwn(roam.attrs, "data-lesson-target"));
roam.setAttribute("aria-pressed", "true");
flush();
screen.fire("keydown", { target: canvas, key: "w" });
screen.fire("keydown", { target: canvas, key: "ArrowLeft" });
assert(Object.hasOwn(places.attrs, "data-lesson-target"));
places.value = "23";
screen.fire("change", { target: places });
assert(Object.hasOwn(inspect.attrs, "data-lesson-target"));
selection.append(new Node("h2"));
flush();
finished(1);
screen.querySelectorAll = baseLookup;
screen.replaceChildren();

enter(guide.start("2"));
for (const step of lessons[1].steps) readTarget(step, show("p"));
finished(2);

enter(guide.start("3"));
const docBody = show("section");
const roles = show("button", { 'data-role': "prover" }), form = show("form", { id: "enc-form" });
const prompt = show("label", { id: "enc-prompt" }), log = show("div", { id: "enc-log" });
const answer = show("input", { id: "enc-input" });
docBody.append(roles, form, prompt, log, answer);
form.hidden = true;
guide.frameReady({ ...document, body: docBody });
flush();
assert(Object.hasOwn(roles.attrs, "data-lesson-target"));
prompt.textContent = "Your δ";
form.hidden = false;
flush();
assert.equal(readProgress()[2], 1);
form.hidden = true;
guide.frameReady({ ...document, body: docBody });
assert.equal(readProgress()[2], 1);
assert(panel.textContent.includes("Step 1 of 3"));
form.hidden = false;
flush();
log.textContent = "Play 2/3.";
flush();
assert.equal(readProgress()[2], 2);
form.hidden = true;
log.textContent = "You won 3 of 3 plays as the Prover.";
flush();
finished(3);
guide.frameReady(null);

enter(guide.start("4"));
const [gate, travel, atlasButton, atlasRoad] = lessons[3].steps;
readTarget(gate, show("p"));
displayed(travel, show("button"));
guide.arrive(parseRoute(guidedHash(travel.next, "4")));
displayed(atlasButton, show("button"));
enter(guidedHash(atlasButton.next, "4"));
readTarget(atlasRoad, show("button"));
finished(4);

enter(guide.start("5"));
const [fog, conditional, goToBoard, goToQuest, fltStatement] = lessons[4].steps;
readTarget(fog, show("p"));
readTarget(conditional, show("ul"));
const boardLink = get(panel, node => node.tag === "a" && node.textContent === goToBoard.label);
assert(Object.hasOwn(boardLink.attrs, "data-lesson-target"));
enter(boardLink.attrs.href);
const fltLink = show("a", { href: goToQuest.next });
displayed(goToQuest, fltLink);
assert(screen.fire("click", { target: fltLink, button: 0 }).defaultPrevented);
enter(address);
readTarget(fltStatement, show("pre"));
finished(5);
screen.querySelectorAll = baseLookup;
screen.replaceChildren();
console.log("Lesson guide replay passed for movement, card reading, encounter reload, gateway travel, atlas and fog-to-quest navigation.");

const response = body => ({ ok: true, json: async () => ({ api: "play-api-1", ...body }) });
globalThis.fetch = async (url, options) => {
  if (url.startsWith("/api/quest/")) return response(quest);
  if (url === "/api/check") {
    submitted = JSON.parse(options.body);
    assert.equal(submitted.quest, quest.world + "/" + quest.name);
    return response({ job: "lesson-check", position: 0 });
  }
  assert.equal(url, "/api/job/lesson-check");
  if (submitted.proof === "sorry") return response({ state: "done", verdict: {
    ...verdict, sorry: true, axioms: ["sorryAx"], standard_axioms: false, accepted: false,
  } });
  assert.equal(submitted.proof, proof);
  return response({ state: "done", verdict: provider });
};

const questArgs = enter(guide.start(parseRoute(entryLinks[5].attrs.href).args.id));
const card = new Node("section");
screen.append(card);
await showQuest(card, questArgs);
flush();
assert(get(card, n => n.tag === "pre" && Object.hasOwn(n.attrs, "data-lesson-target")));
button(panel, "Continue").onclick();
const workbenchLink = get(card, n => n.tag === "a" && n.textContent === "Open in the workbench");
assert(Object.hasOwn(workbenchLink.attrs, "data-lesson-target"));
assert(screen.fire("click", { target: workbenchLink, button: 0 }).defaultPrevented);
const workbench = new Node("section");
screen.replaceChildren(workbench);
await showWorkbench(workbench, enter(address));
flush();
const input = screen.querySelector("#lean-proof");
assert(Object.hasOwn(input.attrs, "data-lesson-target"));
assert.equal(input.value, "sorry");
const edit = value => {
  input.value = value;
  input.setSelectionRange(value.length, value.length);
  input.fire("input");
  screen.fire("input", { target: input });
};
const check = button(workbench, "Check");
const checkWithKeyboard = async () => {
  assert(input.fire("keydown", { key: "Enter", ctrlKey: true }).defaultPrevented);
  await waitFor(() => check.attrs["aria-disabled"] === "false");
  flush();
};
edit(proof);
assert(Object.hasOwn(check.attrs, "data-lesson-target"));
edit("sorry");
await checkWithKeyboard();
assert.equal(readProgress()[5], 3);
edit(proof);
await checkWithKeyboard();
assert.equal(readProgress()[5], provider.accepted ? 4 : 3);
if (!provider.accepted) {
  assert(workbench.textContent.includes("Proof rejected."));
  assert(!panel.textContent.includes("Lesson done."));
  assert.equal(provider.axioms_known, false);
}

globalThis.fetch = async (url, options) => {
  if (url === "/api/check") {
    assert.equal(JSON.parse(options.body).proof, proof);
    return response({ job: "lesson-contract", position: 0 });
  }
  assert.equal(url, "/api/job/lesson-contract");
  return response({ state: "done", verdict });
};
const start = performance.now();
await checkWithKeyboard();
assert(panel.textContent.includes("Lesson done."));
assert(workbench.textContent.includes("Accepted by Lean."));
assert.equal(readProgress()[5], 4);
const returned = makeRoot();
guide.list(returned);
assert(returned.textContent.includes("Check your first proof · Done"));
assert.equal(guide.start("6"), null);
assert.equal(guide.start("6", true), guidedHash("#/quest/" + quest.world + "/" + quest.name, 6));
assert.equal(readProgress()[5], 0);
console.log(`Lesson menu, restart, skip and first-proof provider-contract replay passed (${(performance.now() - start).toFixed(1)} ms replay).`);
'''


class WorkbenchReplay(unittest.TestCase):
    def test_workbench(self):
        source = (ROOT / "server/fixtures/training/MathRPG/Training.lean").read_text(encoding="utf-8")
        file = "MathRPG/Training.lean"
        records = []
        for decl in quests.scan(source):
            card = quests.find_declaration(source, decl.name)
            if card["proof_lean"] is not None:
                records.append(Quest("training", decl.name, "mathlib", file, source, card).public(True, True))
        env = {**os.environ, "MATHRPG_TRAINING_REPLAY": json.dumps(records)}
        print(run_node(WORKBENCH_TEST, env), end="", flush=True)

    def test_typeset_page_limit_matches_the_server(self):
        server = re.search(r"^MAX_PAGES = (\d+)$", (ROOT / "server/media.py").read_text(encoding="utf-8"), re.M)
        media = (PLAY / "workbench/media.js").read_text(encoding="utf-8")
        self.assertIn(f"export const TYPESET_PAGES = {server.group(1)};", media)
        self.assertIn(f"shows at most {server.group(1)} pages", (PLAY / "help.js").read_text(encoding="utf-8"))

    def test_first_proof(self):
        source = (ROOT / "server/fixtures/training/MathRPG/Training.lean").read_text(encoding="utf-8")
        root = ROOT / "world/fixtures/lessons"
        fixture = (root / "AddComm.lean").read_text(encoding="utf-8")
        proof = (root / "add_comm.proof").read_text(encoding="utf-8").strip()
        name = "MathRPG.Training.add_comm'"
        card = quests.find_declaration(source, name)
        lesson = quests.find_declaration(fixture, name)
        self.assertEqual(lesson["statement_lean"], card["statement_lean"])
        self.assertEqual(lesson["proof_lean"], card["proof_lean"])
        self.assertEqual(card["proof_lean"], "sorry")
        quest = Quest("training", name, "mathlib", "MathRPG/Training.lean", source, card)

        statement = run_node('''
import { ivtStatement } from "./web/play/lessons/place.js";
console.log(ivtStatement);
''').strip()
        checked, facts = rebuild(quest, proof)
        checked = "import Mathlib.Topology.Order.IntermediateValue\n" + checked
        facts["axioms_line"] += 1
        checked += f"\nuniverse u v\n#check (@intermediate_value_Icc : {statement})\n"
        if os.environ.get("MATHRPG_SKIP_LEAN"):
            self.skipTest("MATHRPG_SKIP_LEAN is set: the real Lean check did not run")
        paths = sorted(ROOT.glob(".lake/packages/*/.lake/build/lib/lean"))
        if not paths or not shutil.which("lean"):     # integration fix: a checkout without the Mathlib build
            self.skipTest("Mathlib's build (.lake) or lean is not here; the provider checks it live")
        env = {**os.environ, "LEAN_PATH": os.pathsep.join(map(str, paths))}
        command = ["lean", "--stdin", "--json"]
        run = subprocess.run(command, input=checked, text=True, encoding="utf-8",
                             capture_output=True, cwd=ROOT, env=env, timeout=300)   # importing Mathlib takes ~50 s on Windows
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        messages = [{"line": line["pos"]["line"], "severity": line["severity"], "text": line["data"]}
                    for line in map(json.loads, run.stdout.splitlines())]
        self.assertIn({"line": facts["axioms_line"], "severity": "information",
                       "text": f"'{name}' does not depend on any axioms"}, messages)
        self.assertTrue(facts["statement_ok"])
        _, provider = verdict(messages, facts)
        result = {"compiles": True, "sorry": False, "axioms": [], "axioms_known": True,
                  "standard_axioms": True, "statement_ok": True, "accepted": True}
        print("Lean compiled the training proof with no axioms and checked the IVT card (one run).", flush=True)
        print(f"Current server verdict for {name}: accepted={provider['accepted']}, "
              f"axioms_known={provider['axioms_known']}.", flush=True)
        env = {**os.environ, "MATHRPG_LESSON_PROOF": json.dumps({"quest": quest.public(True, True),
               "proof": proof, "verdict": result, "provider": provider})}
        print(run_node(LESSON_PROOF_TEST, env), end="", flush=True)


SCENE_TEMPLATES = """
import { templates } from "./web/play/workbench/scene-templates.js";
import { SCENE_TEX_COMMANDS, checkArgument } from "./web/play/workbench/scene.js";
const bad = [
  [{ tex: "x+1", caption: "", transform: { kind: "write" } },
   { tex: "x+2", caption: "", transform: { kind: "replace", from: "{1}", to: "2" } }],
  [{ tex: "\\\\input{x}", caption: "", transform: { kind: "write" } }],
  [{ tex: "\\\\frac{a}{b}", caption: "", transform: { kind: "write" } },
   { tex: "\\\\frac{a}{b}", caption: "", transform: { kind: "highlight", term: "a" } }],
];
process.stdout.write(Buffer.from(JSON.stringify({ templates, commands: [...SCENE_TEX_COMMANDS],
  problems: templates.map(item => checkArgument(item.steps)), bad: bad.map(checkArgument) })).toString("base64"));
"""


class SceneTemplates(unittest.TestCase):
    """Every ready-made scene passes the provider's validator, and the browser checks agree with it."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(base64.b64decode(run_node(SCENE_TEMPLATES)).decode("utf-8"))
        spec = importlib.util.spec_from_file_location("video_render", ROOT / "video" / "render.py")
        cls.render = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.render)

    def test_templates_pass_the_provider_validator(self):
        self.assertGreaterEqual(len(self.data["templates"]), 20)
        ids = [item["id"] for item in self.data["templates"]]
        self.assertEqual(len(ids), len(set(ids)))
        for item, problems in zip(self.data["templates"], self.data["problems"]):
            with self.subTest(template=item["id"]):
                spec = {"spec": "mathrpg-scene/1", "kind": "argument", "id": item["id"], "layer": "V0",
                        "title": item["title"], "seed": "0000000000000000", "banner": "picture, not proof",
                        "sources": [], "steps": item["steps"]}
                self.render.read_spec(json.dumps(spec))
                self.assertEqual(problems, [])

    def test_browser_and_provider_agree(self):
        self.assertEqual(set(self.data["commands"]), set(self.render.world_scenes.TEX_COMMANDS))
        self.assertTrue(all(self.data["bad"]))
        for steps in ([{"tex": "x+1", "caption": "", "transform": {"kind": "write"}},
                       {"tex": "x+2", "caption": "", "transform": {"kind": "replace", "from": "{1}", "to": "2"}}],
                      [{"tex": r"\input{x}", "caption": "", "transform": {"kind": "write"}}],
                      [{"tex": r"\frac{a}{b}", "caption": "", "transform": {"kind": "write"}},
                       {"tex": r"\frac{a}{b}", "caption": "", "transform": {"kind": "highlight", "term": "a"}}]):
            with self.assertRaises(ValueError):
                self.render.validate_argument(steps)


DISCLOSURE_TEST = r'''
import assert from "node:assert/strict";
import { discloseControls } from "./web/world3d/app.js";

// A small element tree with attributes, capture and bubble listeners, and mutation records delivered on flush().
const queue = [], observers = [];
let focused = null;
class El {
  constructor(id, parent = null, tag = "div") {
    Object.assign(this, { id, tag, attrs: { id }, children: [], listeners: [], parent: null, value: "", text: "" });
    this.onclick = null;
    parent?.append(this);
  }
  append(node) { node.parent?.children.splice(node.parent.children.indexOf(node), 1); node.parent = this; this.children.push(node); }
  after(node) { const list = this.parent.children; node.parent?.children.splice(node.parent.children.indexOf(node), 1);
    node.parent = this.parent; list.splice(list.indexOf(this) + 1, 0, node); }
  get textContent() { return this.text; }
  set textContent(value) { this.text = value; }
  get hidden() { return this.hasAttribute("hidden"); }
  set hidden(value) { value ? this.setAttribute("hidden", "") : this.removeAttribute("hidden"); }
  get inert() { return this.hasAttribute("inert"); }
  set inert(value) { value ? this.setAttribute("inert", "") : this.removeAttribute("inert"); }
  hasAttribute(key) { return Object.hasOwn(this.attrs, key); }
  getAttribute(key) { return this.attrs[key] ?? null; }
  setAttribute(key, value) { this.attrs[key] = String(value); queue.push({ target: this, attributeName: key }); }
  removeAttribute(key) { if (!this.hasAttribute(key)) return; delete this.attrs[key]; queue.push({ target: this, attributeName: key }); }
  contains(node) { for (; node; node = node.parent) if (node === this) return true; return false; }
  matches(selector) {
    if (selector === "[data-lesson-target]") return this.hasAttribute("data-lesson-target");
    if (selector.startsWith(".")) return this.attrs.class === selector.slice(1);
    return selector === "#" + this.id;
  }
  closest(selector) { for (let node = this; node; node = node.parent) if (node.matches(selector)) return node; return null; }
  *walk() { for (const child of this.children) { yield child; yield* child.walk(); } }
  querySelector(selector) { return [...this.walk()].find(node => node.matches(selector)) ?? null; }
  addEventListener(type, fn, options = {}) { this.listeners.push({ type, fn, capture: Boolean(options.capture) }); }
  dispatch(type, extra = {}) {
    let stopped = false;
    const event = { type, target: this, ...extra, preventDefault() {}, stopPropagation() { stopped = true; } };
    const path = []; for (let node = this; node; node = node.parent) path.push(node);
    const run = (node, capture) => { for (const l of node.listeners) if (l.type === type && l.capture === capture && !stopped) l.fn(event); };
    for (const node of [...path].reverse().slice(0, -1)) { run(node, true); if (stopped) return event; }
    run(this, true); if (!stopped && type === "click") this.onclick?.(event); run(this, false);
    for (const node of path.slice(1)) { if (stopped) break; run(node, false); }
    return event;
  }
  click() { this.dispatch("click"); }
  focus() { focused = this; }
}
globalThis.MutationObserver = class {
  constructor(callback) { this.callback = callback; observers.push(this); }
  observe(target, options) { this.target = target; this.options = options; }
  disconnect() { observers.splice(observers.indexOf(this), 1); }
};
const flush = () => {
  for (let round = 0; queue.length && round < 20; round++) {
    const records = queue.splice(0);
    for (const observer of [...observers]) {
      const { target, options } = observer;
      const mine = records.filter(r => (r.target === target || options.subtree && target.contains(r.target)) &&
        (r.attributeName === null ? options.childList : options.attributes &&
          (!options.attributeFilter || options.attributeFilter.includes(r.attributeName))));
      if (mine.length) observer.callback(mine);
    }
  }
  assert.equal(queue.length, 0, "mutations settle");
};

function viewer(atlas = false) {
  const doc = new El("document"), root = new El("root", doc);
  root.ownerDocument = doc;
  const header = new El("header", root), row = new El("row", header); row.attrs.class = "title-row";
  const toggles = new El("view-toggles", row), control = new El("view-control", toggles);
  const button = new El("view-button", control, "button"), menu = new El("view-menu", control);
  const roam = new El("roam", menu, "button"), orbit = new El("orbit", menu, "button");
  for (const id of ["speed", "layout", "colour", "flow", "gates-toggle"]) new El(id, menu);
  const legendToggle = new El("legend-toggle", toggles, "button"), infoToggle = new El("info-toggle", toggles, "button");
  const toolbar = new El("toolbar", root); toolbar.attrs.class = "toolbar";
  const places = new El("places", toolbar, "select"), actions = new El("place-actions", toolbar);
  const enter = new El("enter", actions, "button"), inspect = new El("inspect", actions, "button");
  const depth = new El("depth", actions);
  const main = new El("main", root), info = new El("info", main), keyLegend = new El("key-legend", info);
  const legend = new El("legend-block", keyLegend), selection = new El("selection", main);
  actions.hidden = depth.hidden = selection.hidden = true;
  roam.setAttribute("aria-pressed", "false"); orbit.setAttribute("aria-pressed", "true");
  const controller = new AbortController();
  const disclosure = discloseControls(root, { atlas, signal: controller.signal });
  // What renderer.js does with the same ids: one button each for the legend (L) and the panel (I), two camera modes.
  const setMode = mode => { roam.setAttribute("aria-pressed", mode === "roam"); orbit.setAttribute("aria-pressed", mode === "orbit"); };
  roam.onclick = () => setMode("roam");
  orbit.onclick = () => setMode("orbit");
  legendToggle.onclick = () => { legend.hidden = !legend.hidden; };
  infoToggle.onclick = () => { info.hidden = !info.hidden; };
  return { doc, root, header, row, button, menu, roam, orbit, legendToggle, infoToggle, toolbar, places, actions,
    enter, inspect, depth, info, legend, selection, disclosure, control };
}

// View: aria-expanded follows the panel; Esc closes it and gives the focus back; a click elsewhere closes it.
{
  const v = viewer();
  flush();
  assert.equal(v.button.getAttribute("aria-expanded"), "false");
  assert(!v.menu.hasAttribute("data-open"));
  v.button.click(); flush();
  assert.equal(v.button.getAttribute("aria-expanded"), "true");
  assert(v.menu.hasAttribute("data-open"));
  focused = null;
  const esc = v.menu.querySelector("#flow").dispatch("keydown", { key: "Escape" });
  assert(!v.menu.hasAttribute("data-open"));
  assert.equal(focused, v.button);
  v.button.click(); flush();
  v.menu.querySelector("#layout").dispatch("pointerdown");
  assert(v.menu.hasAttribute("data-open"), "a click inside View keeps it open");
  v.toolbar.dispatch("pointerdown");
  assert(!v.menu.hasAttribute("data-open"), "a click outside View closes it");
  // One camera toggle: orbit → free roam → orbit, with its label.
  assert.equal(v.roam.textContent, "Camera: orbit");
  v.roam.click(); flush();
  assert.equal(v.roam.getAttribute("aria-pressed"), "true");
  assert.equal(v.roam.textContent, "Camera: free roam");
  v.roam.click(); flush();
  assert.equal(v.roam.getAttribute("aria-pressed"), "false");
  assert.equal(v.orbit.getAttribute("aria-pressed"), "true");
  assert.equal(v.roam.textContent, "Camera: orbit");
  // A lesson step pointing at the camera switch counts as an open View.
  v.roam.setAttribute("data-lesson-target", ""); flush();
  assert.equal(v.button.getAttribute("aria-expanded"), "true");
  v.roam.removeAttribute("data-lesson-target"); flush();
  assert.equal(v.button.getAttribute("aria-expanded"), "false");
  // During a gateway journey the toolbar is inert, and so is View.
  v.button.click(); v.toolbar.inert = true; flush();
  assert(v.control.inert && !v.menu.hasAttribute("data-open"));
  v.toolbar.inert = false; flush();
  assert(!v.control.inert);
}

// Key: one visible button; L (#legend-toggle) and I (#info-toggle) both open and close the whole panel.
{
  const v = viewer();
  assert(v.legendToggle.hidden && !v.infoToggle.hidden);
  v.info.hidden = true; flush();         // renderer.js on a small screen: legend shown, panel closed
  v.disclosure.ready(); flush();
  assert(!v.info.hidden && !v.legend.hidden, "the key opens when either part was open");
  v.legendToggle.click(); flush();      // L
  assert(v.info.hidden && v.legend.hidden);
  v.legendToggle.click(); flush();      // L
  assert(!v.info.hidden && !v.legend.hidden);
  v.infoToggle.click(); flush();        // I
  assert(v.info.hidden && v.legend.hidden);
  v.infoToggle.click(); flush();        // I
  assert(!v.info.hidden && !v.legend.hidden);
}

// Place actions: hidden until a place is chosen; depth only with a selection.
{
  const v = viewer();
  flush();
  assert(v.actions.hidden && v.depth.hidden);
  v.places.value = "23"; v.places.dispatch("change"); flush();
  assert(!v.actions.hidden && v.depth.hidden);
  v.selection.hidden = false; flush();
  assert(!v.actions.hidden && !v.depth.hidden);
  v.selection.hidden = true; v.places.value = ""; queue.push({ target: v.places, attributeName: null }); flush();
  assert(v.actions.hidden && v.depth.hidden, "a new realm (fresh place list) hides them again");
}

// The atlas has no View; its key is the legend alone, moved under the title.
{
  const v = viewer(true);
  assert(v.control.hidden && v.infoToggle.hidden && !v.legendToggle.hidden);
  assert.equal(v.legend.parent, v.header);
  assert.equal(v.header.children[v.header.children.indexOf(v.row) + 1], v.legend);
}
console.log("Viewer disclosure passed (View menu, camera toggle, Key on L and I, place actions, atlas).");
'''


class ViewerDisclosure(unittest.TestCase):
    """Design step 3: the world viewer shows the search, View, Key and Tools; the rest waits behind them."""

    @staticmethod
    def markup():
        app = (ROOT / "web/world3d/app.js").read_text(encoding="utf-8")
        return re.search(r"const markup = `(.*?)`;", app, re.S).group(1)

    @classmethod
    def ancestors(cls):
        found = {}

        class Tree(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if "id" in attrs:
                    found[attrs["id"]] = ([i for _, i in self.stack if i], attrs)
                if tag not in {"input", "br", "img", "meta", "link"}:
                    self.stack.append((tag, attrs.get("id")))

            def handle_endtag(self, tag):
                while self.stack and self.stack.pop()[0] != tag:
                    pass

        Tree().feed(cls.markup())
        return found

    def test_view_menu_holds_the_moved_controls(self):
        tree = self.ancestors()
        for moved in ("roam", "orbit", "speed", "layout", "colour", "flow", "gates-toggle"):
            with self.subTest(control=moved):
                self.assertIn("view-menu", tree[moved][0])
        for kept in ("place-search", "places", "view-button", "info-toggle", "back", "atlas-button"):
            with self.subTest(control=kept):
                self.assertNotIn("view-menu", tree[kept][0])
        button = tree["view-button"][1]
        self.assertEqual((button["aria-expanded"], button["aria-controls"]), ("false", "view-menu"))
        self.assertIn("hidden", tree["orbit"][1])      # one camera toggle (#roam) is visible
        self.assertIn("legend-block", tree)
        self.assertIn("key-legend", tree["legend-block"][0])
        self.assertIn("info", tree["key-world"][0])
        self.assertIn("hidden", tree["place-actions"][1])
        for action in ("enter", "inspect", "depth"):
            self.assertIn("place-actions", tree[action][0])
        css = (PLAY / "viewer.css").read_text(encoding="utf-8")
        self.assertIn("#view-menu:not([data-open]):not(:has([data-lesson-target])) { display:none; }", css)

    def test_keys_still_reach_the_controls(self):
        renderer = (ROOT / "web/world3d/renderer.js").read_text(encoding="utf-8")
        self.assertIn('key === "l") { $("legend-toggle").click(); return; }', renderer)
        self.assertIn('key === "i") { $("info-toggle").click(); return; }', renderer)
        self.assertIn('key === "g" && !$("gates-toggle").hidden) { $("gates-toggle").click(); return; }', renderer)
        self.assertIn('setMode(c().mode === "orbit" ? "roam" : "orbit");', renderer)
        tree = self.ancestors()
        for id in ("legend-toggle", "info-toggle", "layout", "colour", "speed", "orbit", "roam", "flow",
                   "gates-toggle", "places", "enter", "inspect", "atlas-button", "back", "depth", "info", "legend"):
            self.assertIn(id, tree)

    def test_disclosure_behaviour(self):
        print(run_node(DISCLOSURE_TEST), end="", flush=True)


# Player vocabulary (design step 6, game-shell.md): the words a player reads. Retired words may stay in code
# (identifiers, JSON keys, CSS classes, comments) but not in visible text.
RETIRED = re.compile(r"\b(realms?|dominions?|land share|assumed land|scaffold(?:s|ing)?)\b", re.I)
CORE_WORDS = ("World", "Place", "Road", "Fog", "Quest")
FEATURE_WORDS = ("Atlas", "Gateway", "Raid", "Encounter", "Lesson", "Workbench", "Journal")
# The renderer's self-checks (from checkPlaceVectors to the end of renderer.js) are test code, not player text.
SELF_CHECKS = "\nexport function checkPlaceVectors("
# HTML attributes whose values are names for code, not text.
CODE_ATTRIBUTES = re.compile(r'\s(?:id|class|for|href|src|name|type|role|aria-controls|aria-labelledby|data-[\w-]+)'
                             r'="[^"]*"')
IDENTIFIER = re.compile(r"[a-z_$][\w$.-]*")


def js_strings(source):
    """The string literals of a JavaScript source, without comments, regular expressions or ${…} expressions."""
    out, i, n, last = [], 0, len(source), ""

    def template(i):   # source[i] is just after the opening backtick; returns (text, index after the closing one)
        text = []
        while i < n and source[i] != "`":
            if source[i] == "\\":
                text.append(source[i:i + 2]); i += 2
            elif source.startswith("${", i):
                depth, i = 1, i + 2
                start = i
                while i < n and depth:
                    c = source[i]
                    if c in "\"'":
                        i = quoted(i)[1]; continue
                    if c == "`":
                        inner, i = template(i + 1); out.append(inner); continue
                    depth += c == "{"
                    depth -= c == "}"
                    i += 1
                text.append(" ")
            else:
                text.append(source[i]); i += 1
        return "".join(text), i + 1

    def quoted(i):
        q, j = source[i], i + 1
        while j < n and source[j] != q:
            j += 2 if source[j] == "\\" else 1
        return source[i + 1:j], j + 1

    while i < n:
        c = source[i]
        if source.startswith("//", i):
            i = source.find("\n", i) if "\n" in source[i:] else n
        elif source.startswith("/*", i):
            i = source.index("*/", i) + 2
        elif c == "/" and (last in "(,=:[!&|?{};+-*%<>~^" or last == "" or source[max(0, i - 7):i].rstrip().endswith("return")):
            j, klass = i + 1, False
            while j < n and (source[j] != "/" or klass):
                if source[j] == "\\": j += 1
                elif source[j] == "[": klass = True
                elif source[j] == "]": klass = False
                j += 1
            i, last = j + 1, ")"
        elif c in "\"'":
            text, i = quoted(i); out.append(text); last = ")"
        elif c == "`":
            text, i = template(i + 1); out.append(text); last = ")"
        else:
            if not c.isspace(): last = c
            i += 1
    return out


def visible_texts(path):
    source = path.read_text(encoding="utf-8")
    if path.name == "renderer.js":
        source = source[:source.index(SELF_CHECKS)]
    if path.suffix == ".html":
        scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", source, re.S)
        source = re.sub(r"<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->", " ", source, flags=re.S)
        texts = [source] + [s for script in scripts for s in js_strings(script)]
    else:
        texts = js_strings(source)
    return [CODE_ATTRIBUTES.sub(" ", text) for text in texts
            if not IDENTIFIER.fullmatch(text)]


class PlayerVocabulary(unittest.TestCase):
    FILES = sorted({*PLAY.glob("*.js"), *PLAY.glob("lessons/*.js"), *PLAY.glob("workbench/*.js"),
                    *(ROOT / "web/world3d").glob("*.js"), PLAY / "index.html", ROOT / "web/world3d/index.html",
                    ROOT / "web/index.html"})

    def test_no_retired_words_in_visible_text(self):
        for path in self.FILES:
            for text in visible_texts(path):
                found = RETIRED.search(text)
                with self.subTest(file=path.relative_to(ROOT).as_posix(), text=text[:80]):
                    self.assertIsNone(found, f"retired player word {found and found.group(0)!r}")

    def test_scanner_sees_strings_not_code(self):
        sample = ('const realm = x.realm; // a realm\n/* scaffold */ el("dt", "Realm"); f(/re"alm/);\n'
                  'g(`${count.format(summary.realm)} places, the realm`, "scaffold", \'the land share\');')
        self.assertEqual([t for t in js_strings(sample) if not IDENTIFIER.fullmatch(t)],
                         ["Realm", "  places, the realm", "the land share"])

    def test_help_glossary(self):
        words = (PLAY / "help.js").read_text(encoding="utf-8")
        glossary = words[words.index("words: ["):words.index("controls: [")]
        terms = re.findall(r"<dt>([^<]+)</dt>", glossary)
        self.assertEqual(terms, [*CORE_WORDS, *FEATURE_WORDS])

    def test_controls_name_the_current_viewer(self):
        help_text = (PLAY / "help.js").read_text(encoding="utf-8")
        controls = help_text[help_text.index("controls: ["):help_text.index("symbols: [")]
        for old in ("Camera group", "What you see"):
            self.assertNotIn(old, controls)
        for word in ("View button", "Key button", "Speed", "Layout", "Colour by", "Road flow", "Gates", "L or I"):
            self.assertIn(word, controls)


SETTINGS_TEST = r'''
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { clearProgress, confirmStep, isProgressKey, readSave, resetSettings, worldDetailOf, writeSave }
  from "./web/play/settings.js";

class Store {
  constructor(entries = []) { this.map = new Map(entries); }
  get length() { return this.map.size; }
  key(i) { return [...this.map.keys()][i] ?? null; }
  getItem(key) { return this.map.has(key) ? this.map.get(key) : null; }
  setItem(key, value) { this.map.set(key, String(value)); }
  removeItem(key) { this.map.delete(key); }
}
const vectors = JSON.parse(await readFile("web/play/test_vectors_play.json", "utf8")).wholeProof;
const defaults = { reducedMotion: false, quality: "auto", meter: false };

// World detail: "whole" is saved and read back; the default (summit) and bad values are not stored.
for (const [stored, expected] of vectors.settings) {
  const store = new Store(), storage = () => store;
  store.setItem("mathrpg:play", JSON.stringify({ settings: { theme: "dark", ...stored }, last: "#/world/rh" }));
  const save = readSave(storage);
  assert.equal(save.settings.worldDetail, expected ?? undefined, JSON.stringify(stored));
  assert.equal(worldDetailOf(save.settings), expected ?? "summit");
  assert.equal(writeSave(save, storage), true);
  assert.deepEqual(readSave(storage), save);
}
assert.equal(worldDetailOf(undefined), "summit");
console.log(`World detail save and restore passed (${vectors.settings.length} vectors, summit by default).`);

// Start over: two steps, and only "Yes, start over" clears anything.
const entries = [
  ["mathrpg:play", JSON.stringify({ settings: { theme: "dark", drawDistance: "far", worldDetail: "whole" },
    last: "#/world/rh?place=X" })],
  ["mathrpg:lessons", "[4,0,0,0,0,0]"], ['mathrpg:raid-claim:["../../rank/raid-flt.json","FLT.X"]', "1"],
  ["mathrpg:workbench:flt/FLT.X:abc", "{}"], ["mathrpg:scratch:v1", "{}"], ["mathrpg:tex-page", "dark"],
  ["another-page", "x"],
];
const store = new Store(entries), storage = () => store;
let focused = null, runs = 0;
const element = () => ({ hidden: false, attrs: {}, listeners: [], onclick: null,
  setAttribute(key, value) { this.attrs[key] = value; }, focus() { focused = this; },
  addEventListener(type, fn) { this.listeners.push([type, fn]); }, click() { this.onclick?.(); },
  key(key) { for (const [type, fn] of this.listeners) if (type === "keydown") fn({ key, preventDefault() {}, stopPropagation() {} }); } });
const parts = { button: element(), box: element(), yes: element(), cancel: element() };
confirmStep(parts, () => { runs++; assert.equal(clearProgress(storage), true); });
const untouched = () => { assert.equal(runs, 0); assert.deepEqual([...store.map], entries); };
assert.equal(parts.box.hidden, true);
parts.yes.click();                       // the yes button of a closed question does nothing
untouched();
parts.button.click();                    // "Start over…" only asks
assert.equal(parts.box.hidden, false);
assert.equal(parts.button.attrs["aria-expanded"], "true");
assert.equal(focused, parts.cancel);
untouched();
parts.cancel.click();
assert.equal(parts.box.hidden, true);
assert.equal(focused, parts.button);
untouched();
parts.button.click();
parts.box.key("Escape");
assert.equal(parts.box.hidden, true);
untouched();
parts.button.click();
parts.yes.click();
assert.equal(runs, 1);
assert.deepEqual([...store.map.keys()].sort(), ["another-page", "mathrpg:play", "mathrpg:scratch:v1", "mathrpg:tex-page",
  "mathrpg:workbench:flt/FLT.X:abc"]);
assert.deepEqual(readSave(storage), { settings: { ...defaults, drawDistance: "far", worldDetail: "whole" },
  last: null });
assert.equal(clearProgress(() => { throw new Error("Storage disabled"); }), false);
assert(isProgressKey("mathrpg:lessons") && isProgressKey("mathrpg:raid-claim:x"));
assert(!isProgressKey("mathrpg:play") && !isProgressKey("mathrpg:scratch:v1") && !isProgressKey(null));
// Reset settings puts the settings back and keeps the progress and the last place.
store.setItem("mathrpg:lessons", "[1,0,0,0,0,0]");
writeSave({ ...readSave(storage), last: "#/atlas" }, storage);
const settings = readSave(storage).settings;
assert.equal(resetSettings(settings, storage), true);
assert.deepEqual(settings, defaults);
assert.deepEqual(readSave(storage), { settings: defaults, last: "#/atlas" });
assert.equal(store.getItem("mathrpg:lessons"), "[1,0,0,0,0,0]");
console.log("Start over passed (asks first; clears lessons, working-on-it marks and the last place; keeps settings and drafts).");
'''


WHOLE_PROOF_TEST = r'''
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { FULL_FORMAT, FULL_WORLDS, FullPlaces, FullSession, FullUnsupported, createFullParser, districtPalette,
  fullQuestion, fullWorldFor, streamFull } from "./web/world3d/full.js";

const vectors = JSON.parse(await readFile("web/play/test_vectors_play.json", "utf8")).wholeProof;
// The mapping covers rh only.
assert.deepEqual(JSON.parse(JSON.stringify(FULL_WORLDS)), vectors.worlds);
assert.equal(fullWorldFor("rh"), FULL_WORLDS.rh);
for (const id of ["flt", "ivt", "reciprocity", "masullo", "", null, undefined, "__proto__", "toString", "constructor"]) {
  assert.equal(fullWorldFor(id), null, String(id));
}
assert.equal(fullQuestion(FULL_WORLDS.rh), "The whole proof adds 765,870 places (11.4 MB download). Load it?");

const style = { legend: [["top", "#FF7333", "top"], ["d0", "#74A9E5", "GlobalTheory (9743)"],
  ["d1", "#D684AD", "UpperTheory (2)"], ["other", "#9C9384", "other namespaces (131)"]], colours: { other: "#9C9384" } };
const palette = districtPalette(style);
assert.deepEqual(palette.names, ["GlobalTheory", "UpperTheory", "other namespaces"]);
assert.deepEqual(palette.colours, ["#74A9E5", "#D684AD", "#9C9384"]);

// The incremental parser, fed in pieces of every size: lines (and names, numbers, \r\n) split across pieces.
const rows = [["GlobalTheory.a", 259, 1.5, -2], ["UpperTheory.b.c", 12, -0.25, 3.75], ["Nat", 0, 0, 0],
  ["Foo.ℝ_bar", 7, 10, -0.1], ["globaltheory.lower", 3, 2, 2]];
const text = [FULL_FORMAT, "GlobalTheory.a\t259\t1.5\t-2", "UpperTheory.b.c\t12\t-0.25\t3.75\r", "", "Nat\t0\t0\t0",
  "Foo.ℝ_bar\t7\t1e1\t-1e-1", "globaltheory.lower\t3\t2\t2"].join("\n");   // no newline at the end
const check = places => {
  assert.equal(places.count, rows.length);
  rows.forEach(([name, rank, x, z], i) => {
    assert.equal(places.name(i), name);
    assert.equal(places.ranks[i], rank);
    assert.deepEqual([...places.positions.subarray(3 * i, 3 * i + 3)], [Math.fround(x), 2 * rank, Math.fround(z)]);
    assert.equal(places.find(name), i);
  });
  assert.deepEqual([...places.districts.subarray(0, places.count)], [0, 1, 2, 2, 2]);
  assert.equal(places.district(1), "UpperTheory");
  assert.equal(places.find("GlobalTheory"), -1);
  assert.deepEqual(places.search("globaltheory").map(p => p.name), ["GlobalTheory.a", "globaltheory.lower"]);
  assert.deepEqual(places.search("Nat"), [{ name: "Nat", rank: 0, full: 2 }]);
  assert.deepEqual(places.search("upper", 5).map(p => p.full), [1]);
  assert.deepEqual(places.search("zzz"), []);
};
for (const size of [1, 2, 3, 7, 16, 40, text.length]) {
  const places = new FullPlaces(palette, 2, 2);   // room for two: the arrays grow
  const parser = createFullParser(places);
  for (let i = 0; i < text.length; i += size) parser.feed(text.slice(i, i + size));
  check(parser.end());
}
const fails = (input, pattern) => {
  const parser = createFullParser(new FullPlaces(palette));
  assert.throws(() => { parser.feed(input); parser.end(); }, pattern);
};
fails("# mathrpg-full/2\tname\trank\tx\tz\n", /Not a whole-proof file/);
fails("", /Not a whole-proof file/);
fails(FULL_FORMAT + "\nA\t1\t2\n", /line 2: expected name, rank, x and z/);
fails(FULL_FORMAT + "\nA\t1\t2\t3\t4\n", /line 2: expected/);
fails(FULL_FORMAT + "\nA\t1.5\t2\t3\n", /line 2: rank or position/);
fails(FULL_FORMAT + "\nA\t1\tx\t3\n", /line 2: rank or position/);
console.log(`Whole-proof parser passed (${rows.length} places, pieces of 1 to ${text.length} characters, bad lines).`);

// Streamed from a small gzip file in five-byte pieces, as a browser's fetch body would arrive.
const zipped = gzipSync(Buffer.from(text));
let fetched = 0, clock = 0;
const fetch = async () => {
  fetched++;
  return { ok: true, body: new ReadableStream({ start(controller) {
    for (let i = 0; i < zipped.length; i += 5) controller.enqueue(zipped.subarray(i, i + 5));
    controller.close();
  } }) };
};
const seen = [];
const streamed = await streamFull("fixture.tsv.gz", { palette, height: 2, capacity: 1, fetch,
  onProgress: places => seen.push(places.count), now: () => (clock += 20), pause: async () => {} });
check(streamed);
assert.equal(fetched, 1);
assert(seen.length > 1 && seen.at(-1) === rows.length && seen.every((n, i) => !i || n >= seen[i - 1]));
// A server that sent the file with Content-Encoding: gzip: the browser has unpacked it already.
check(await streamFull("fixture.tsv.gz", { palette, height: 2, pause: async () => {},
  fetch: async () => new Response(text) }));
await assert.rejects(streamFull("fixture.tsv.gz", { palette, fetch, Decompression: null }), FullUnsupported);
await assert.rejects(streamFull("missing", { palette, fetch: async () => ({ ok: false, status: 404 }) }), /404/);
assert.equal(fetched, 1);   // without DecompressionStream nothing is fetched
console.log(`Whole-proof stream passed (gzip in ${Math.ceil(zipped.length / 5)} pieces, ${seen.length} progress calls, no DecompressionStream, 404).`);

// The session: in Summit mode, or for a world without a file, there is nothing to offer (so nothing is fetched).
const session = new FullSession();
assert.equal(session.offer("rh", false), null);
assert.equal(session.offer("flt", true), null);
assert.deepEqual(session.offer("rh", true), { entry: FULL_WORLDS.rh, answer: null });
session.answer("rh", "later");
assert.equal(session.offer("rh", true).answer, "later");
assert.equal(session.offer("rh", false), null);
let starts = 0;
const job = session.load("rh", async progress => { starts++; progress(streamed); return streamed; });
assert.equal(session.load("rh", async () => { starts++; }), job);
assert.equal(await job.done, streamed);
assert.equal(job.places, streamed);
assert.equal(starts, 1);
const retry = new FullSession();
retry.answer("rh", "load");
const failed = retry.load("rh", async () => { throw new Error("offline"); });
await assert.rejects(failed.done, /offline/);
assert.equal(retry.offer("rh", true).answer, null);                   // asked again on the next visit
const second = retry.load("rh", async () => streamed);
assert.notEqual(second, failed);
assert.equal(await second.done, streamed);
console.log("Whole-proof session passed (nothing offered in Summit mode, one download per world, failures forgotten).");

// The real file: every place of the closure of riemannHypothesis that the summit scene leaves out, on its ground.
const scene = JSON.parse(await readFile(vectors.scene, "utf8"));
const parts = new Map();
for (const file of FULL_WORLDS.rh.files) parts.set(file, await readFile(file));
assert.equal([...parts.values()].reduce((sum, part) => sum + part.length, 0), FULL_WORLDS.rh.bytes);
for (const part of parts.values()) assert(part.length < 5 * 1024 * 1024);   // the public tree's file limit
const started = performance.now();
const real = await streamFull([...parts.keys()], { palette: districtPalette(scene.style), height: scene.ground.height,
  capacity: FULL_WORLDS.rh.places, fetch: async file => new Response(parts.get(file)), pause: async () => {} });
const ms = performance.now() - started;
assert.equal(real.count, FULL_WORLDS.rh.places);
assert.equal(real.count + scene.nodes.length, vectors.closure);
const shown = new Set(scene.nodes.map(node => node.name));
let top = Infinity;
for (let i = 0; i < real.count; i++) {
  assert(!shown.has(real.name(i)));
  assert(real.ranks[i] <= top);   // highest first
  top = real.ranks[i];
  assert.equal(real.positions[3 * i + 1], real.ranks[i] * scene.ground.height);
}
assert.equal(real.find(real.name(123456)), 123456);
assert.equal(real.palette.names.length, 10);
console.log(`Whole-proof file passed (${real.count} places + ${scene.nodes.length} summit = ${vectors.closure}; ` +
  `streamed and parsed in ${Math.round(ms)} ms).`);
'''


class SettingsStartOver(unittest.TestCase):
    """World detail and Start over on the settings screen (game-shell.md §2)."""

    def test_world_detail_and_start_over(self):
        print(run_node(SETTINGS_TEST), end="", flush=True)

    def test_progress_keys_match_the_code(self):
        # Every mathrpg:* key in the browser is either progress (Start over clears it) or kept on purpose.
        self.assertIn('const progressKey = "mathrpg:lessons";', (PLAY / "lessons.js").read_text(encoding="utf-8"))
        self.assertIn("`mathrpg:raid-claim:${", (ROOT / "web/world3d/raid.js").read_text(encoding="utf-8"))
        progress = ("mathrpg:lessons", "mathrpg:raid-claim:")
        kept = ("mathrpg:play", "mathrpg:workbench:", "mathrpg:scratch:v1", "mathrpg:tex-page")
        for path in [*PLAY.rglob("*.js"), *(ROOT / "web/world3d").glob("*.js")]:
            for key in re.findall(r'["`](mathrpg:[\w:-]*)', path.read_text(encoding="utf-8")):
                with self.subTest(file=path.relative_to(ROOT).as_posix(), key=key):
                    self.assertTrue(key.startswith(progress + kept), key)

    def test_start_over_only_behind_its_question(self):
        settings = (PLAY / "settings.js").read_text(encoding="utf-8")
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        self.assertEqual(settings.count("actions.startOver()"), 1)
        self.assertIn('confirmStep(parts("start-over"), () => actions.startOver());', settings)
        self.assertIn("{ startOver, resetSettings: settings => resetSettings(settings) }", shell)
        self.assertEqual(len(re.findall(r"\bstartOver\b", shell)), 2)   # its definition and the settings screen
        self.assertEqual(len(re.findall(r"\bclearProgress\(", shell)), 1)


class WholeProof(unittest.TestCase):
    """The RH whole-proof point layer (web/world3d/full.js) and its wiring in the viewer."""

    def test_parser_stream_session_and_real_file(self):
        print(run_node(WHOLE_PROOF_TEST), end="", flush=True)

    def test_viewer_fetches_only_after_whole_proof_and_load(self):
        renderer = (ROOT / "web/world3d/renderer.js").read_text(encoding="utf-8")
        # One fetch path, inside loadFull; loadFull runs only after a "load" answer.
        self.assertEqual(renderer.count("streamFull("), 1)
        load = renderer.index("function loadFull(")
        self.assertLess(load, renderer.index("streamFull("))
        self.assertLess(renderer.index("streamFull("), renderer.index("function clearFullSelection("))
        calls = [m.start() for m in re.finditer(r"\bloadFull\(", renderer) if m.start() != load + len("function ")]
        self.assertEqual(len(calls), 2)
        for at in calls:
            before = renderer[max(0, at - 120):at]
            self.assertTrue('offer.answer === "load"' in before or 'fullSession.answer(world, "load");' in before,
                            before)
        self.assertIn('const wanted = legacy ? params.get("detail") === "whole" : worldDetailOf(settings) === "whole";',
                      renderer)
        self.assertIn("const offer = fullSession.offer(worldId, wanted);", renderer)
        self.assertIn('if (!offer || offer.answer === "later") return showWholeProof("");', renderer)
        # The layer is one buffer pair and one draw call, under the summit; picking numbers its places after the nodes.
        self.assertIn("gl.drawArrays(gl.POINTS, 0, full.count);", renderer)
        self.assertIn("gl.uniform1i(f.uBase, this.world.nodes.length);", renderer)

    def test_search_passes_the_result(self):
        search = (ROOT / "web/world3d/search.js").read_text(encoding="utf-8")
        self.assertIn("openPlace(place.name, place);", search)
        renderer = (ROOT / "web/world3d/renderer.js").read_text(encoding="utf-8")
        self.assertIn("place?.full >= 0 && renderer.full ? openFull(place.full) : navigation.open(name)", renderer)


MAP_FACTS_TEST = r'''
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { atlasFacts, colourFact, groundFact, groundKind, worldFacts } from "./web/world3d/renderer.js";
import { World } from "./web/world3d/scene.js";
import { compassColours, loadAtlas } from "./web/world3d/atlas.js";
import { readSave, writeSave } from "./web/play/settings.js";
import { FullSession } from "./web/world3d/full.js";

const vectors = JSON.parse(readFileSync("web/play/test_vectors_play.json", "utf8")).mapFacts;
const scene = path => {
  const text = readFileSync(path, "utf8");
  return path.endsWith(".json") ? JSON.parse(text) : JSON.parse(text.match(/const S = ([^\r\n]+);/)[1]);
};

// Each kind of world file is recognised from the file itself, and every catalogue world is a layered one: none falls
// back to "not recorded".
for (const [path, kind] of vectors.kinds) assert.equal(groundKind(scene(path)), kind, path);
const catalogue = readdirSync("worlds").filter(name => name.endsWith("-world-3d.html"));
assert(catalogue.length >= 200);
for (const name of catalogue) assert.equal(groundKind(scene(`worlds/${name}`)), vectors.catalogueKind, name);
assert.equal(groundKind({ nodes: [{ name: "A.b", rank: 1, x: 0, y: 2, z: 5 }] }), "unknown");
assert.match(groundFact({ nodes: [{ name: "A.b", rank: 1, x: 0, y: 2, z: 5 }] }, "classic"), /not recorded/);

// The ground: classic per kind (the summit's words are its own info line); the other layouts from LAYOUT_INFO.
for (const [path, kind] of vectors.kinds) assert.equal(groundFact(scene(path), "classic"), vectors.ground[kind], path);
const ivt = new World(scene("topology/ivt-world-3d.html"));
for (const mode of ["metric", "polar"]) assert.equal(groundFact(ivt.scene, mode), vectors.ground[mode], mode);
for (const mode of ivt.layouts.keys()) assert(!/not recorded/.test(groundFact(ivt.scene, mode)), mode);
for (const [path, mode, text] of vectors.colour) assert.equal(colourFact(scene(path), mode), text, `${path} ${mode}`);

// The rows: places (Lean's ground apart), roads, rank range, height, the current layout, colour; the whole proof adds
// its count (its ranks lie inside the summit's range: the longest chain goes down to rank 0).
for (const [path, places, ranks] of vectors.places) {
  const world = new World(scene(path)), rows = new Map(worldFacts(world));
  assert.equal(rows.get("Places"), places, path);
  assert.equal(rows.get("Rank"), ranks, path);
  assert(rows.get("Roads").startsWith(world.roads.length.toLocaleString("en")), path);
  assert.equal(rows.get("Layout (classic)"), groundFact(world.scene, "classic"));
}
const rh = new World(scene("topology/rh-world-3d.json"));
const full = { count: 3, places: { ranks: Int32Array.from([12, 7, 9]) } };
let rows = new Map(worldFacts(rh, { full }));
assert.equal(rows.get("Places"), "14,835 shown + 3 whole-proof places");
assert.equal(rows.get("Rank"), "0 to 344");
rows = new Map(worldFacts(ivt, { mode: "compass", colourMode: "area", raid: true }));
assert(rows.has("Layout (composition compass)") && rows.has("Raid"));
assert.equal(rows.get("Colour"), colourFact(ivt.scene, "area"));

// The atlas: counts from the data, the stress of its layout, the colour groups by name.
globalThis.fetch = async url => {
  const path = fileURLToPath(url);
  if (!existsSync(path)) return { ok: false, status: 404 };
  return { ok: true, json: async () => JSON.parse(readFileSync(path, "utf8")), text: async () => readFileSync(path, "utf8") };
};
const atlas = await loadAtlas();
const facts = new Map(atlasFacts(atlas, [...compassColours.keys()]));
assert.equal(facts.get("Worlds"), vectors.atlas.worlds);
assert(facts.get("Roads").startsWith(vectors.atlas.roads.toLocaleString("en") + ":"));
assert(facts.get("Position").includes(`stress ${vectors.atlas.stress}`) && facts.get("Position").includes("Jaccard"));
assert(facts.get("Colour").includes("Algebra") && facts.get("Colour").includes("Category theory"));

// Map facts is on by default; only "off" is kept in the save.
class Store {
  constructor() { this.map = new Map(); }
  getItem(key) { return this.map.get(key) ?? null; }
  setItem(key, value) { this.map.set(key, String(value)); }
}
for (const [stored, expected] of vectors.settings) {
  const store = new Store(), storage = () => store;
  store.setItem("mathrpg:play", JSON.stringify({ settings: stored }));
  const save = readSave(storage);
  assert.equal(save.settings.mapFacts, expected ?? undefined, JSON.stringify(stored));
  writeSave(save, storage);
  assert.deepEqual(readSave(storage), save);
}

// Whole proof in View: turning it on forgets a "Not now", so the Load question comes back; a "Load" stays.
const session = new FullSession();
session.answer("rh", "later");
session.ask("rh");
assert.equal(session.offer("rh", true).answer, null);
session.answer("rh", "load");
session.ask("rh");
assert.equal(session.offer("rh", true).answer, "load");
assert.equal(session.offer("ivt", true), null);
console.log(`Map facts passed (${catalogue.length} catalogue worlds layered; ring, summit, layouts, colours, atlas, save).`);
'''


class MapFacts(unittest.TestCase):
    """Map facts (28.11): what height, the ground and colour mean; Whole proof in View."""

    def test_texts_kinds_and_save(self):
        if len(list((ROOT / "worlds").glob("*-world-3d.html"))) < 200:
            self.skipTest("the world pages are not built in this copy (git ignores them; the public copy ships them)")
        print(run_node(MAP_FACTS_TEST), end="", flush=True)

    def test_markup_and_wiring(self):
        tree = ViewerDisclosure.ancestors()
        for toggle in ("facts-toggle", "whole-toggle"):
            self.assertIn("view-menu", tree[toggle][0])
        self.assertIn("hidden", tree["whole-toggle"][1])
        self.assertEqual(tree["facts-toggle"][1]["aria-controls"], "map-facts")
        box = tree["map-facts"][1]
        self.assertNotIn("view-menu", tree["map-facts"][0])
        self.assertEqual((box["aria-labelledby"], box["aria-live"]), ("map-facts-title", "off"))
        # The frame rate is hidden from screen readers and is not part of the region's name.
        self.assertEqual(tree["map-facts-fps"][1].get("aria-hidden"), "true")
        self.assertNotIn("map-facts-title", tree["map-facts-fps"][0])
        renderer = (ROOT / "web/world3d/renderer.js").read_text(encoding="utf-8")
        self.assertIn('$("whole-toggle").hidden = !fullWorldFor(worldId);', renderer)
        self.assertIn("if (on) fullSession.ask(worldId);", renderer)
        self.assertIn("facts.rate(factsFrames * 1000 / (now - factsStart));", renderer)   # the world's one frame loop
        self.assertIn('map.append($("map-facts"));', renderer)                            # the atlas
        css = (PLAY / "viewer.css").read_text(encoding="utf-8")
        self.assertIn(".map-facts { position:absolute; left:8px; top:8px;", css)
        help_text = (PLAY / "help.js").read_text(encoding="utf-8")
        self.assertIn("Map facts", help_text)




CAMERA_SWITCH_TEST = r'''
import assert from "node:assert/strict";
import { Simulation, projection, project } from "./web/world3d/camera.js";
const nodes = [];
for (let i = 0; i < 40; i++) nodes.push({ x: Math.cos(i) * 10, y: (i % 7) - 3, z: Math.sin(i * 1.3) * 10 });
const ids = nodes.map((_, i) => i);
const width = 800, height = 600;
const sim = new Simulation({});
sim.refit({ center: [0, 0, 0], span: 30 }, nodes, ids, width, height);
sim.camera = { ...sim.camera, yaw: 0.9, pitch: 0.35, zoom: 1.7 };
sim.sync();
const near = [nodes[0], nodes[5], nodes[11], { x: 0, y: 0, z: 0 }];
const shot = () => near.map(n => project(n, projection(sim.camera, width, height)));
const before = shot();
sim.setMode("roam", nodes, ids, width, height);
assert.equal(sim.camera.mode, "roam");
assert.equal(sim.camera.yaw, 0.9);
assert.equal(sim.camera.pitch, 0.35);
shot().forEach((p, i) => assert(Math.hypot(p[0] - before[i][0], p[1] - before[i][1]) < 1e-6, `orbit to roam ${i}`));
sim.setMode("orbit", nodes, ids, width, height);
const back = shot();
back.forEach((p, i) => assert(Math.hypot(p[0] - before[i][0], p[1] - before[i][1]) < 1e-6, `round trip ${i}`));
assert(Math.abs(sim.camera.zoom - 1.7) < 1e-9);
sim.camera = { ...sim.camera, mode: "roam", eye: [3, 1, -25], yaw: 0.2, pitch: -0.1, zoom: 1 };
sim.sync();
const roamShot = shot();
sim.setMode("orbit", nodes, ids, width, height);
shot().forEach((p, i) => assert(Math.hypot(p[0] - roamShot[i][0], p[1] - roamShot[i][1]) < 1e-6, `roam to orbit ${i}`));
sim.refit({ center: [0, 0, 0], span: 30 }, nodes, ids, width, height);
assert.deepEqual(sim.camera.center, [0, 0, 0]);
console.log("camera switch ok");
'''


class CameraSwitch(unittest.TestCase):
    def test_tab_keeps_the_view(self):
        self.assertIn("camera switch ok", run_node(CAMERA_SWITCH_TEST))


ATLAS_ISLANDS_TEST = r'''
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
globalThis.fetch = async url => {
  const path = fileURLToPath(url);
  if (!existsSync(path)) return { ok: false, status: 404 };
  return { ok: true, json: async () => JSON.parse(readFileSync(path, "utf8")), text: async () => readFileSync(path, "utf8") };
};
const { AtlasFrame, ATLAS_HUBS, atlasRoadChoice, loadAtlas } = await import("./web/world3d/atlas.js");
const { atlasFacts } = await import("./web/world3d/renderer.js");
const { atlasRegionsOf, atlasRoadsOf, readSave } = await import("./web/play/settings.js");
const atlas = await loadAtlas();
assert.deepEqual([...atlas.islands.keys()].sort(), ["compass", "folder"]);
const frame = new AtlasFrame(atlas, 1536, 1536, "folder");
assert.equal(frame.grouping, "folder");
for (const item of frame.regions) {
  const at = item.region.islands.folder;
  assert.equal(item.x, at.x * 1000);
  assert.equal(item.y, -at.y * 1000);
}
assert.equal(frame.islands.length, atlas.islands.get("folder").regions.length);
const road = frame.roads[0];
frame.arrange("compass");
assert.equal(frame.islands.length, atlas.islands.get("compass").regions.length);
assert.equal(road.x, (road.from.x + road.to.x) / 2);
assert(frame.regions.some(item => item.x !== item.region.islands.folder.x * 1000));
frame.arrange(null);
assert.equal(frame.islands.length, 0);
assert.equal(frame.regions[0].x, frame.regions[0].region.position.x * 1000);
assert(frame.regions.some(item => item.lift > 0) && Math.max(...frame.regions.map(item => item.lift)) === 160);
const two = atlasRoadChoice(atlas, 2);
assert(![...two].some(r => ATLAS_HUBS.includes(r.a) || ATLAS_HUBS.includes(r.b)));
const worlds = new Set(atlas.roads.flatMap(r => [r.a, r.b]).filter(id => !ATLAS_HUBS.includes(id)));
assert(two.size <= 2 * worlds.size);
for (const id of worlds) {
  const own = atlas.roads.filter(r => (r.a === id || r.b === id) && !ATLAS_HUBS.includes(r.a) && !ATLAS_HUBS.includes(r.b));
  const best = Math.max(0, ...own.map(r => r.count));
  if (own.length) assert(own.some(r => two.has(r) && r.count === best), id);
}
assert.equal(atlasRoadChoice(atlas, "all"), null);
assert.equal(atlasRoadChoice(atlas, 0).size, 0);
frame.arrange("folder");
frame.showRoads(0);
frame.update(800, 600, frame.centerX, frame.centerY, 0.3, null, "ivt");
const shown = frame.items.slice(0, frame.count).filter(item => item.road);
assert(shown.length > 0 && shown.every(item => item.road.a === "ivt" || item.road.b === "ivt"));
const rows = new Map(atlasFacts(atlas, ["Mathlib.Algebra"], { grouping: "folder", roads: 2 }));
assert(rows.get("Regions").startsWith("Folder of the statement: 15 islands"));
assert(rows.get("Height").includes("rank of its own statement"));
assert(rows.get("Roads").includes("each world's 2 with the most gateways"));
assert.equal(atlasRegionsOf({}), "folder");
assert.equal(atlasRoadsOf({ atlasRoads: 5 }), 2);
const store = new Map([["mathrpg:play", JSON.stringify({ settings: { atlasRegions: "compass", atlasRoads: 2 } })]]);
const save = readSave(() => ({ getItem: key => store.get(key) ?? null }));
assert.equal(save.settings.atlasRegions, "compass");
assert.equal(save.settings.atlasRoads, undefined);
console.log("atlas islands ok");
'''


class AtlasIslands(unittest.TestCase):
    def test_islands_roads_and_heights(self):
        self.assertIn("atlas islands ok", run_node(ATLAS_ISLANDS_TEST))


CONSOLE_TEST = r'''
import assert from "node:assert/strict";
import { commands, execute, words, matchWorlds, SCREENS, LAB_TOOLS, MAX_WORDS } from "./web/play/console.js";
import { parseRoute } from "./web/play/routes.js";
const went = [];
const ctx = {
  navigate: hash => went.push(hash), back: () => went.push("back"), leave: href => went.push(href),
  site: () => null, worlds: async () => [["ivt", "Intermediate value theorem"], ["Q1", "Gödel's incompleteness theorem"],
    ["Q2", "Gödel's completeness theorem"], ["flt", "FLT"]],
  where: () => "Menu › Atlas", facts: () => null, camera: () => false, draw: () => false, view3d: () => false,
  atlasChoice: (label, value) => went.push(`${label}=${value}`) > 0,
  history: () => ["help"], clear: () => went.push("clear"),
};
const help = await execute("help", ctx);
for (const name of Object.keys(commands)) assert(help.some(line => line.trimStart().startsWith(name)), name);
assert.deepEqual(await execute("rm -rf /", ctx), ["No such command: rm. Type help."]);
assert.deepEqual(await execute("constructor", ctx), ["No such command: constructor. Type help."]);
assert.deepEqual(await execute("__proto__", ctx), ["No such command: __proto__. Type help."]);
assert.deepEqual(await execute("   ", ctx), []);
for (const hash of Object.values(SCREENS)) assert(parseRoute(hash), hash);
await execute("open workbench", ctx);
assert.equal(went.at(-1), "#/workbench");
await execute("go ivt", ctx);
assert.equal(went.at(-1), "#/world/ivt");
await execute("go godels compl", ctx);
assert.equal(went.at(-1), "#/world/Q2");
const many = await execute("go godel", ctx);
assert.equal(many[0], "Several worlds match:");
assert.equal(went.at(-1), "#/world/Q2");
assert.deepEqual(await execute("site", ctx), ["This copy of the game has no website beside it."]);
assert.match((await execute("lab aphorism", ctx))[1], /aphorism_lab\.py/);
assert.equal((await execute("lab", ctx)).length, Object.keys(LAB_TOOLS).length + 1);
assert.match((await execute("go ${alert(1)}", ctx))[0], /No world matches/);
assert.deepEqual(await execute("regions group", ctx), ["Regions: group."]);
assert.equal(went.at(-1), "Regions=compass");
assert.deepEqual(await execute("roads 2", ctx), ["Roads: 2 per world."]);
assert.equal(went.at(-1), "Roads per world=2");
assert.deepEqual(await execute("roads 5", ctx), ["roads 0|1|2|3|4|6|all"]);
assert.match((await execute("draw far", ctx))[0], /3D map/);
assert.equal(words("a ".repeat(50)).length, MAX_WORDS);
assert.equal(words("x".repeat(500))[0].length, 200);
assert.deepEqual(matchWorlds([["a", "Abel"]], ""), []);
console.log("console ok");
'''


class Console(unittest.TestCase):
    def test_commands(self):
        self.assertIn("console ok", run_node(CONSOLE_TEST))

    def test_console_evaluates_nothing(self):
        source = (ROOT / "web" / "play" / "console.js").read_text(encoding="utf-8")
        for word in ("eval(", "Function(", "innerHTML", "outerHTML", "insertAdjacentHTML", "fetch(", "import(",
                     "localStorage", "sessionStorage", "document.write"):
            self.assertNotIn(word, source)


TEX_TEST = r'''
import assert from "node:assert/strict";
const { notesHTML } = await import("./web/play/workbench/tex.js");
const open = String.fromCharCode(0xE000), close = String.fromCharCode(0xE001);
assert.equal(notesHTML(`x ${open} y`).html, "<p>x  y</p>");
assert.equal(notesHTML(`a ${open}7${close} b`).html, "<p>a 7 b</p>");
assert.equal(notesHTML(close + open).html, "");
const list = notesHTML(String.raw`\begin{itemize}\item a ` + open + String.raw` \end{itemize} \[y\] z`).html;
assert.match(list, /^<ul><li>a<\/li><\/ul><span class="tex-display">/);
assert.match(list, /<p>z<\/p>$/);
console.log("tex ok");
'''


class TexPreview(unittest.TestCase):
    def test_private_use_markers_in_the_source(self):
        command = ["node", "--input-type=module", "--eval", TEX_TEST]
        run = subprocess.run(command, cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("tex ok", run.stdout)


JOB_TEST = r'''
import assert from "node:assert/strict";
const calls = [];
let state = "queued";
globalThis.fetch = async (path, options = {}) => {
  calls.push([options.method ?? "GET", path]);
  options.signal?.throwIfAborted();
  const body = options.method === "POST" ? { api: "play-api-1", job: "j1", position: 0 }
    : { api: "play-api-1", job: "j1", state };
  return { ok: true, json: async () => body };
};
const { runJob } = await import("./web/play/workbench/provider.js");

const visit = new AbortController();
const running = runJob("/api/check", {}, () => {}, { signal: visit.signal, pause: async () => visit.abort() });
await running.catch(() => {});
assert.deepEqual(calls.filter(([method]) => method === "DELETE"), [["DELETE", "/api/job/j1"]]);

calls.length = 0;
state = "done";
const done = await runJob("/api/check", {}, () => {}, { signal: new AbortController().signal });
assert.equal(done.state, "done");
assert.equal(calls.filter(([method]) => method === "DELETE").length, 0);
console.log("jobs ok");
'''


class ProviderJobs(unittest.TestCase):
    def test_leaving_cancels_the_job_on_the_provider(self):
        command = ["node", "--input-type=module", "--eval", JOB_TEST]
        run = subprocess.run(command, cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("jobs ok", run.stdout)


LOADER_TEST = r'''
import assert from "node:assert/strict";
const { isLoading, watchLoading } = await import("./web/play/loader.js");
const node = (text, outside = false) => ({ textContent: text, closest: selector => outside && selector === "#tools-drawer, [hidden]" ? {} : null });
let statuses = [];
const attrs = new Set();
const root = { querySelectorAll: () => statuses, setAttribute: (k) => attrs.add(k), removeAttribute: (k) => attrs.delete(k) };
const on = new Set();
const overlay = { toggleAttribute: (k, v) => v ? on.add(k) : on.delete(k), hasAttribute: k => on.has(k) };
const timers = [];
const schedule = (f) => { timers.push(f); return timers.length; };
const flush = () => { while (timers.length) timers.shift()(); };
let changed;
const observe = callback => { changed = callback; return { observe() {}, disconnect() {} }; };

assert.equal(isLoading(root), false);
statuses = [node("Loading the claims…")];
assert.equal(isLoading(root), true);
statuses = [node("Loading journal…", true)];
assert.equal(isLoading(root), false);
statuses = [node("Loading scene…", true)];
assert.equal(isLoading(root), false);
statuses = [node("The claims could not be loaded (503).")];
assert.equal(isLoading(root), false);

statuses = [];
on.add("data-on");
const watch = watchLoading(root, overlay, { schedule, cancel: () => {}, observe });
assert.equal(on.has("data-on"), false);
statuses = [node("Loading quest…")];
changed();
flush();
assert.equal(on.has("data-on"), true);
assert.ok(attrs.has("aria-busy"));
statuses = [];
changed();
flush();
assert.equal(on.has("data-on"), false);
assert.ok(!attrs.has("aria-busy"));
statuses = [node("Loading quest…")];
changed();
statuses = [];
flush();
assert.equal(on.has("data-on"), false);
watch.stop();
console.log("loader ok");
'''


class LoadingScreen(unittest.TestCase):
    def test_overlay_follows_loading_lines(self):
        command = ["node", "--input-type=module", "--eval", LOADER_TEST]
        run = subprocess.run(command, cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("loader ok", run.stdout)

    def test_markup_and_motion_setting(self):
        page = (PLAY / "index.html").read_text(encoding="utf-8")
        self.assertIn('<div id="loader" class="loader" aria-hidden="true" data-on>', page)
        self.assertLess(page.index("./tokens.css"), page.index("./viewer.css"))
        css = (PLAY / "shell.css").read_text(encoding="utf-8")
        self.assertIn('backdrop-filter: blur(6px)', css)
        self.assertIn(':root[data-reduced-motion="true"] .loader[data-on] img { animation: none; }', css)
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        self.assertIn("dataset.reducedMotion = String(save.settings.reducedMotion === true)", shell)


BACKDROP_TEST = r"""
import assert from "node:assert/strict";
const b = await import("./web/play/backdrop.js");
const { readSave, writeSave } = await import("./web/play/settings.js");
assert.deepEqual(b.timeline(0, 5), { index: 0, next: 1, local: 0, cut: 0 });
assert.equal(b.timeline(b.SCENE_SECONDS * 5 + 1, 5).index, 0);
assert.equal(b.timeline(b.SCENE_SECONDS * 4 + 1, 5).next, 0);
assert(b.timeline(b.SCENE_SECONDS - b.CUT_SECONDS / 2, 5).cut > 0.4);
assert.deepEqual(b.toCamera([0, 0, 10], { pos: [0, 0, 0], yaw: 0, pitch: 0 }), [0, 0, 10]);
const up = b.toCamera([0, 5, 0], b.lookAt([0, 0, 0], [0, 5, 0]));
assert(Math.abs(up[0]) < 1e-9 && Math.abs(up[1]) < 1e-9 && Math.abs(up[2] - 5) < 1e-9);
assert.equal(b.clipSegment([0, 0, -1], [0, 0, -2]), null);
assert.deepEqual(b.clipSegment([0, 0, -1], [0, 0, 3])[0], [0, 0, b.NEAR]);
assert.equal(b.scenes.length, 5);
for (let t = 0; t < b.SCENE_SECONDS * 5; t += 0.37) {
  const lines = b.frameLines(t, 1280, 720);
  assert(lines.length > 0, `no lines at ${t}`);
  assert(lines.every(l => l.slice(0, 4).every(Number.isFinite)), `bad line at ${t}`);
}
const strokes = [];
const ctx = { clearRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() { strokes.push(this.strokeStyle); } };
const canvas = { clientWidth: 400, clientHeight: 300, width: 0, height: 0, getContext: () => ctx };
const queue = [];
let cancelled = 0;
const changes = [];
const abort = new AbortController();
const motion = b.startBackdrop(canvas, { signal: abort.signal, frame: f => queue.push(f), stopFrame: () => cancelled++,
  onChange: on => changes.push(on), ratio: () => 1 });
assert.equal(canvas.width, 400);
assert(strokes.length > 0);
assert.equal(motion.playing(), true);
queue.shift()(0);
queue.shift()(500);
assert(Math.abs(motion.time() - 0.1) < 1e-9);
motion.toggle();
assert.equal(motion.playing(), false);
assert.equal(cancelled, 1);
motion.toggle();
assert.equal(motion.playing(), true);
abort.abort();
assert.equal(motion.playing(), false);
assert.deepEqual(changes, [true, false, true]);
const still = b.startBackdrop(canvas, { playing: false, frame: f => queue.push(f), onChange: on => changes.push(on), ratio: () => 1 });
assert.equal(still.playing(), false);
assert.equal(changes.at(-1), false);
let raw = null;
const store = () => ({ getItem: () => raw, setItem: (k, v) => { raw = v; } });
writeSave({ settings: { ...readSave(store).settings, backdrop: false }, last: null }, store);
assert.equal(readSave(store).settings.backdrop, false);
writeSave({ settings: { ...readSave(store).settings, backdrop: true }, last: null }, store);
assert.equal("backdrop" in readSave(store).settings, false);
console.log("backdrop ok");
"""


class TitleBackdrop(unittest.TestCase):
    def test_scenes_camera_and_stop_switch(self):
        command = ["node", "--input-type=module", "--eval", BACKDROP_TEST]
        run = subprocess.run(command, cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("backdrop ok", run.stdout)

    def test_title_screen_wires_the_backdrop(self):
        shell = (PLAY / "shell.js").read_text(encoding="utf-8")
        self.assertIn('import { startBackdrop } from "./backdrop.js";', shell)
        self.assertIn("titleBackdrop(pending?.signal);", shell)
        self.assertIn('"Stop the background animation"', shell)
        css = (PLAY / "shell.css").read_text(encoding="utf-8")
        self.assertIn(".backdrop-toggle {", css)
        self.assertIn('.title-live[data-backdrop="on"] { animation: grid-slide', css)
        self.assertIn(':root[data-reduced-motion="true"] .title-live[data-backdrop="on"] { animation: none; }', css)


if __name__ == "__main__":
    unittest.main()
