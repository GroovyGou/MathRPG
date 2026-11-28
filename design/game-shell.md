# One game: the shell, the proving loop and claiming

Status: draft for review (23.11.2026).
Tasks: MR-0051 to MR-0059. After them comes the larger map: MR-0048, MR-0049 and MR-0050.

## 1. Why

Today the game is a set of separate pages, each with its own link:
- the visual grammar and encounters (`web/index.html`);
- the 3D world, with a scene chosen by URL (`web/world3d/?scene=…`);
- the atlas, the raid board, fog and the benchmark, each reached through URL parameters.

Testing currently goes through many separate links, and that feels scattered.

The goal is one system with:
- a main menu;
- start and continue;
- a few teaching lessons;
- a help page;
- every game loop we have.

No work is lost: every existing page and link keeps working. The world grows only after this, so that the two changes do not get mixed up.

## 2. Screens and addresses

One entry page, `web/play/index.html`. `tools/serve.py` prints its address. It uses hash routes, so any screen can be linked, reloaded or bookmarked:

| Route | Screen | Built from |
|---|---|---|
| `#/` | **Title and main menu**: Play, Learn, My work, and a settings cog in the corner | new (design step 1, 27.11) |
| `#/learn` | **Learn**: Lessons, Encounters and Help, each with one line on what it is for | new (design step 1) |
| `#/mywork` | **My work**: Journal and Workbench, each with one line | new (design step 1) |
| `#/lessons`, `#/lesson/<n>` | **Lessons**: short guided steps with progress | new (MR-0053) |
| `#/atlas` | Atlas of worlds and gateways | `world3d/atlas.js` (MR-0032) |
| `#/world/<id>?layout=…&colour=…&place=…` | A world in 3D | `world3d` viewer (MR-0003 … MR-0046) |
| `#/world/<id>?raid=1`, `…&quest=<name>` | A world with its **raid layer** on; a quest card in its panel | design step 2 (below) |
| `#/encounters`, `#/encounter/<id>` | ε-δ encounters | `web/index.html`, `grammar.js` (MR-0001, MR-0020) |
| `#/raids`, `#/raid/<world>` | Index of raids; a raid board (a raid with a map opens its world's raid layer) | `world3d/raid.js` (MR-0012) |
| `#/quest/<world>/<name>` | **Quest card** | new (MR-0054, MR-0056) |
| `#/workbench/<world>/<name>` | **Workbench**: editor, goals, notes, video | new (MR-0056) |
| `#/journal` | The player's proofs, demos, write-ups and videos | `contrib.py`, `demo.py` data (MR-0057) |
| `#/help`, `#/help/<topic>` | Help: words of the game, controls, symbols, kinds, fog, categories, sources | new |
| `#/settings` | Theme, quality, draw distance, World detail, motion, frame-rate meter; Start over and Reset settings | new (World detail and Start over 28.11; World detail also in View as Whole proof) |

**The main menu** (design step 1, 27.11) has three verbs and a cog:
- **Play** continues where the player left off: the last screen or place in the save. On a first visit, with nothing saved, it opens the atlas. It replaces Continue and New game. The menu screens (`#/`, `#/learn`, `#/mywork`, `#/settings`) are not saved as a place to resume.
- **Learn** opens `#/learn`: Lessons, Encounters, Help, in that order.
- **My work** opens `#/mywork`: Journal, Workbench.
- **Settings** is a cog icon link in the top corner of the title screen (accessible name "Settings"), not a menu row.
- **Raids** are not a menu row; they are a layer of the map (design step 2, below). `#/raids` and `#/raid/<world>` keep working, as do all the other routes in the table and old bookmarks. Raid boards hang under the atlas in the location trail (below).
- **Start over** is on the settings screen (below), not in the menu; lessons also keep their own restart.

**The location trail** (design step 4, 27.11) replaces the old top bar of links. It shows where the player is, from the menu down; every part is a link except the last, the current page (`aria-current="page"`). It is a `<nav aria-label="You are here">` with an ordered list, built by one pure function, `trail(route, labels)` in `web/play/routes.js` (tested in `world/test_play.py` against `menu.trail` in `web/play/test_vectors_play.json`, one address per route at least):

| Address | Trail |
|---|---|
| `#/` | none |
| `#/learn`, `#/lessons`, `#/lesson/3` | Menu › Learn › Lessons › Lesson 3 |
| `#/encounter/<id>`, `#/help/<topic>` | Menu › Learn › Encounters › *id*; Menu › Learn › Help › *topic title* |
| `#/mywork`, `#/journal`, `#/workbench/<world>/<name>` | Menu › My work › Workbench › *name* |
| `#/atlas`, `#/world/<id>?place=<name>` | Menu › Atlas › *world* › *place* |
| `#/raids`, `#/raid/<world>`, `#/quest/<world>/<name>` | Menu › Atlas › Raids; Menu › Atlas › *world* › Raid board › *name* |
| `#/world/<id>?raid=1`, `…&quest=<name>` (or `…&place=<name>`) | Menu › Atlas › *world* › Raid board › *name* |
| `#/settings` | Menu › Settings |

- World names come from the atlas (its region labels) once the shell has loaded it; until then, and for a world the atlas does not know, the trail shows the id. A raid without a world of its own (Masullo's route) hangs under Raids: Menu › Atlas › Raids › *raid*.
- Links into the map keep the map's own settings (layout, colour, a running lesson) and drop the place, as M does.
- The trail is redrawn on every route change and whenever the viewer rewrites the address (a new place, a gateway), through the same history adapter the shell already gives the viewer.
- On a narrow screen it stays on one line: the parts between Menu and the current page shrink first and end in an ellipsis, each keeping its whole name as a tooltip.
- Inside the game the viewer's own **Back** and **Atlas** buttons (and its gateway path) are hidden: the trail does their job. Their keys still work (Backspace back, M atlas). A lesson step that points at the Atlas button shows it while it is the step's target. The standalone page `web/world3d/index.html` keeps its buttons.

**The world viewer shows less at once** (design step 3, 27.11). Always in sight: the place search and the place list (the main way to go somewhere), a **View** button, a **Key** button and the shell's **Tools**. The rest waits behind them:
- **View** is a disclosure button (`#view-button`, `aria-expanded`, `aria-controls="view-menu"`) over a small panel under the header: the camera switch, Speed, Layout, Colour by, Road flow and Gates (Gates only in a world with gateways, as before), **Whole proof** (only in a world with a whole-proof file, 28.11) and **Map facts** (28.11, below). Esc closes it and gives the focus back to View; a click elsewhere closes it; it is inert while the viewer travels through a gateway.
- **The camera switch** is one toggle, `#roam` (`aria-pressed`, labelled "Camera: orbit" or "Camera: free roam"); the old orbit button `#orbit` stays in the markup, hidden, for the renderer. Tab on the map still switches.
- **Key** is one panel (`#info`) with two parts: what the shapes and colours mean (the legend) and what this world shows (This world, Layout, Controls). L and I both open and close it; the legend and the panel keep their own saved settings and follow each other. It opens when either was open before (the legend is on by default). On the atlas the key is the legend alone, under the title.
- **Enter place** and **select place** appear once a place is chosen in the list or on the map; the **depth** buttons once a place is selected. Keys 1, 2, 3, 0 and Esc work as before.
- Every id the renderer, the lessons and the tests use is kept (`#legend-toggle`, `#info-toggle`, `#layout`, `#colour`, `#speed`, `#orbit`, `#roam`, `#flow`, `#gates-toggle`, `#places`, `#enter`, `#inspect`, `#atlas-button`). A lesson step that points inside View (the first lesson's free roam step) shows the panel while it is the step's target. The wiring is `discloseControls()` in `web/world3d/app.js`, tested in `world/test_play.py` (`ViewerDisclosure`). The standalone page `web/world3d/index.html` gets the same viewer.

**Raids are a layer of the map** (design step 2, 27.11), so "walk the map, open a quest, prove it" takes one screen.
- **The Raid switch.** In a world that is a raid's map (the shell's `raids` registry: `map` is the world id; today FLT and the Riemann hypothesis) a **Raid** toggle (`#raid-toggle`, `aria-pressed`, `aria-controls="raid"`) stands beside View and Key. Other worlds have none.
- **In the address.** The layer is `?raid=1` on `#/world/<id>`, so it survives a reload and a bookmark. The viewer itself still takes the raid file's address in `raid`, as the standalone page always did: the shell translates both ways (`viewerRaidQuery`, `gameRaidQuery` in `web/world3d/raid.js`), and an old link with the file's address still turns the layer on. Turning it on or off redraws the world (the viewer reads its raid once, at the start).
- **On the map.** With the layer on, the viewer draws what it already drew for a raid: the quests as scaffolding, the assumed and unverified places as stone, the critical path, and the quests' labels. FLT's scene also carries its fog. No rendering maths changed.
- **The side panel** is the viewer's raid panel (`#raid`, a region labelled by its heading), along the left of the map: the stats and the land bar, the quests by impact with "working on it (this device)", and the critical path. A finished raid says **Conquered** with the axioms line ("Lean's check of … lists only …"). The Key moves beside it. × or Esc closes it (the layer goes off) and gives the focus back to the Raid switch.
- **A quest in the panel.** A quest's name is a link to `?raid=1&quest=<name>`: the panel shows that quest's card (the same card as `#/quest/<world>/<name>`, with "Open in the workbench" and the upstream links, without "Show on the map"), and the map selects the quest's place and flies to it when the scene has it. "Back to the board" or Esc returns to the board, with the focus on that quest. `#/quest/<world>/<name>` stays a standalone screen.
- **Old routes.** `#/raid/flt` and `#/raid/rh` open their world with the layer on (the address is replaced, a lesson parameter kept). `#/raid/masullo`, Masullo's route without a world, keeps its standalone board. `#/raids` stays the index of every raid; its tiles open a raid on its map, or Masullo's board.
- **On the atlas** a small **Raids** row under the title links the index (`#/raids`) and marks each raid world in words, not colour alone: "FLT: Open raid: *N* open quests", "Riemann hypothesis: Conquered" (`raidMark`). Each mark opens that world with the layer on.
- **Lessons.** The fifth lesson opens the FLT raid layer and picks FLT.Bosses.B4_proof in its panel; the card's Lean statement is read there.
- Tested in `world/test_play.py`: the addresses and redirects (`Raid layer addresses`), the panel's quest links, map flights and card (`Raid layer panel replay`), the atlas marks, the wiring (`test_raid_layer_wiring`, `test_atlas_raid_marks`) and the registry (`test_raid_registry`).

**The tools drawer** beside the map (design step 5) has two tabs, Workbench and Journal; the arrow keys move between them and T opens or closes it. Its old "Go to" tab of links is gone: going somewhere else is the trail's job.

**Player vocabulary** (design step 6, 27.11). The words a player reads are few and always mean the same thing:
- **The core five:** **world**, **place**, **road**, **fog**, **quest**.
- **Feature names**, each explained once where it first appears: **atlas**, **gateway** (a place two worlds share), **raid** (a big formal proof with open quests; the Raid switch says so in its tooltip), **encounter**, **lesson**, **workbench**, **journal**.
- Help opens with **Words of the game** (`#/help/words`, the `words` topic in `web/play/help.js`): one line for each of the five, then one for each feature name.
- **Retired from player text.** The words stay in code, JSON keys, file names and CSS classes, so `rank/raid-*.json` still has `realm`, `land` and `land_share`.

| Was | Now |
|---|---|
| realm (of a raid) | places under the goal (stat tile "Places under the goal", note "everything the goal stands on") |
| realm (a place entered in the viewer) | place you entered ("Places entered", "Place in view", "None here") |
| land, land share | proved, proved share ("Proved 99.99 %", "turns the places above it into proved places") |
| assumed land, assumed places | places resting on an open quest (tile "Resting on quests") |
| quest scaffolding, assumed or unverified (legend) | open quest; resting on an open quest, or unchecked |
| dominion | never in player text |

- The quest kinds keep their accurate Lean labels: "unfinished proof (sorry)" and "assumed result (axiom …)".
- `PlayerVocabulary` in `world/test_play.py` scans the string literals and HTML text of the shipped UI (`web/play`, `web/world3d`, `web/index.html`) for "realm", "dominion", "land share", "assumed land" and "scaffold", skipping comments, identifiers and the renderer's self-checks. It also checks the glossary's terms.

**Settings: World detail and Start over** (28.11).
- **World detail** has two choices: **Summit (fast)**, the default, and **Whole proof (heavy)**. One line under it says what the whole proof adds: every place a world's top stands on, without roads; desktop recommended. It applies to worlds that have a whole-proof file (today only `rh`, below). It is kept in the settings save (`mathrpg:play`) as `worldDetail: "whole"`; like the draw distance, the default is not stored (`worldDetailOf()` in `web/play/settings.js`).
- **Start over** asks first: the button "Start over…" opens "Are you sure?" with **Yes, start over** and **Cancel** (Esc cancels, the focus goes to Cancel). Only the yes clears, through `clearProgress()`: lesson progress (`mathrpg:lessons`), the "working on it" marks (`mathrpg:raid-claim:*`) and the last screen or place (`last` in `mathrpg:play`). The settings, workbench drafts (`mathrpg:workbench:*`), the scratch file (`mathrpg:scratch:v1`) and the notes page colour (`mathrpg:tex-page`) stay. The page then reloads on the title screen, so the lesson guide reads the cleared save.
- **Reset settings** is separate and asks the same way ("Reset every setting?"); it puts every setting back to its default and keeps the progress and the last place.
- Tested in `world/test_play.py` (`SettingsStartOver`): World detail save and restore (`wholeProof.settings` in `web/play/test_vectors_play.json`), the two steps with a fake DOM (nothing is cleared before the yes), what is cleared and kept, and that every `mathrpg:*` key in the code is either progress or kept on purpose.

**The whole proof as a layer** (28.11). A summit world shows its top's summit and the longest chain; `world/full_world.py` writes the rest of the top's closure as `topology/<world>-world-full.tsv.gz` (`# mathrpg-full/1<TAB>name<TAB>rank<TAB>x<TAB>z`, the summit scene's coordinates, height = rank × `ground.height`). For `rh`: 765,870 places, 11.4 MB, which with the scene's 14,835 nodes are exactly the 780,705 places under riemannHypothesis.
- **Which worlds.** `FULL_WORLDS` in `web/world3d/full.js` maps a world id to its file; only `rh` today.
- **Asked once.** With World detail on Whole proof, a world with a file shows, under its status line once the summit is drawn: "The whole proof adds 765,870 places (11.4 MB download). Load it?" with **Load** and **Not now**. The answer holds for this visit of the page (a reload asks again); a world is downloaded at most once per visit and shared when you come back through a gateway. In Summit mode, or for any other world, nothing is asked and the file is never fetched. Without `DecompressionStream` the viewer says so and keeps the summit.
- **Streaming.** `fetch` + `DecompressionStream("gzip")` (skipped when the server already unpacked it) + an incremental parser (`createFullParser`: lines may split across pieces). Progress shows as "Whole proof: N of 765,870 places loaded…". Places go into typed arrays (positions, ranks, district index) and **one string of names** with end offsets: no object per place. Parsing the real file in Node takes about 0.45 s; in the browser the download and parse took about 3.3 s on the local server.
- **Drawing.** One point layer, one `drawArrays(POINTS)` from two buffers (positions and a district byte), uploaded piece by piece while the file comes in. Points are small (about 2 px, a little larger close up) and dim: the district colour of the scene's legend (first part of the name; others the scene's grey) mixed halfway into the background. They are drawn first, without writing depth, so the summit, its roads and the gold chain always draw over them; the draw distance fades them like everything else. The layer shows on the whole world in the classic layout only (its positions have no other layout) and hides while you are inside an entered place. No decimation: the camera maths and frame loop are unchanged.
- **Finding and selecting.** The place search adds whole-proof places after the summit's results (exact names, then names starting with the query, case-insensitive; marked "· whole proof"). Picking draws the layer into the pick buffer first and the summit over it, so a summit place under the pointer always wins; a whole-proof place shows its name and rank as a tooltip. Selecting one (a click, or a search result, which flies the camera to it) shows its name, rank and district in the selection panel with "Whole-proof place: roads not loaded"; enter place and select place are disabled for it with that note. Whole-proof places have no address (`?place=`).
- **The standalone page** `web/world3d/index.html?scene=rh&detail=whole` offers the same.
- **Whole proof in View** (28.11). Players did not find it in the settings, so a world with a whole-proof file (`fullWorldFor(id)`) also has a **Whole proof** toggle (`#whole-toggle`, `aria-pressed`) in View. It sets the same World detail setting (the standalone page: `detail=whole` in its address). Turning it on asks the Load question again, even after Not now (`FullSession.ask`); turning it off removes the layer from the map (a loaded file stays in memory for the visit). Settings › World detail is unchanged.
- Tested in `world/test_play.py` (`WholeProof`): the parser on a small fixture in pieces of every size (a line split across pieces, `\r\n`, bad lines), the stream from a small gzip file in five-byte pieces, a server-unpacked body, no `DecompressionStream`, the session (nothing offered in Summit mode, one download per world), the mapping (rh only), the real file (count, closure, highest first, heights), and the viewer's wiring (one fetch path, only after a Load).

**Map facts** (28.11). The map said nothing about what it means: height is the rank, but what places a node left or right was nowhere on screen.
- **Where.** A small block in the map's top-left corner (`#map-facts`, a region labelled "Map facts", `aria-live="off"`), in a world and on the atlas. On by default; **View › Map facts** (`#facts-toggle`; on the atlas it stands beside 3D, which has no View menu) hides it, kept as `mapFacts: false` in the settings save (the default is not stored). Its heading is a button that folds it to one line; it starts folded on a map narrower than 560 px. It moves beside the raid panel as the Key does, and the Key's height leaves room for it (`--facts-height`).
- **In a world**: its name (the atlas's, as in the trail; the scene's own title only for a world the atlas does not know); places shown (Lean's ground below rank 0 counted apart; "+ N whole-proof places" once that layer is loaded); roads; the rank range; height; the current layout and what left-right means in it; what colour means for the current Colour by; the frame rate; and a link to the Key's Layout tab, named after the world's own "Why …:" line when it has one ("Why a ring: open Key" for `rh`), where the long explanation stays. The "Why" line's lead-in is bold in the Key.
- **What left-right means**, from the code that made each file (`groundKind` and `groundFact` in `web/world3d/renderer.js`, recognised from the file itself):

| Kind | Worlds | Classic layout |
|---|---|---|
| layered (`world/topology.py` `scene`) | ivt and every catalogue world | Left-right is the order inside each rank, chosen so that roads cross less (barycentre sweeps); it means nothing by itself. Depth is the first part of the name: one row per namespace, in alphabetical order. Recognised by checking y = 1.5 × rank and z = 0.6 × namespace index for every place. |
| ring (`world/reciprocity.py` `scene3d`) | reciprocity, flt | Each disc is a district (one group of Lean modules: Mathlib's, and for FLT also the FLT project's), set on a ring in ladder order from quadratic reciprocity to FLT; a place's spot on its disc is a hash of its name; bridges lie between the districts they stand on. |
| summit (`world/summit_world.py`) | rh | The world's own info line: "Left-right and depth: the Jaccard layout of the whole library (places that stand on much the same things lie close)." |
| anything else | | "How left-right and depth were made is not recorded in this world's file." |

  The other layouts use the first two sentences of `LAYOUT_INFO` (after "Height is the rank."). Colour: the world's own "Colour:" info line in District mode (ring worlds: the district), foundation size or dominant area otherwise.
- **On the atlas**: worlds on the map and without mapped places; roads (each world to its four nearest by Jaccard distance, and IVT and Reciprocity to every world, where the pair shares a gateway: `world/catalogue.py` `NEAREST`, `HUBS`); a disc and its size (logarithm of its places); position (classical MDS of the Jaccard distance between world closures, with the layout's stress from `atlas-large.json`; flat, no height); colour (the compass group of its dominant area); fog. The link goes to "What the atlas shows" beside the map.
- **Frame rate.** In a world, frame callbacks per second from the viewer's one frame loop, refreshed every half second (the Settings frame-rate meter keeps its own line). On the atlas, frames drawn per second: it draws only while something moves, so it reads 0 when still. The number is `aria-hidden` and outside the region's heading.
- Tested in `world/test_play.py` (`MapFacts`, vectors `mapFacts` in `web/play/test_vectors_play.json`): the kind of every shipped world file (all catalogue worlds are layered), the texts per kind, layout and colour, the counts, the atlas, the save, Whole proof's question coming back, and the markup.

**World audit** (28.11). `py -3 tools/world_audit.py` checks offline what every world tells the player against its data (structure, the kind of file, the layout the Map facts and info lines describe, every count in titles, legends, labels and info lines, the catalogue and atlas records, ranks against `rank/mathlib.tsv`, and, through Node, the viewer's own Map facts rows and that every raid world opens a scene); `world/test_world_audit.py` runs it in the suite. Findings and decisions: `records/reviews/mathrpg-world-audit-20261128.md` (workspace).
- The layered worlds' Height info line (`world/topology.py` `INFO_WITH_BEDROCK`) said "Left-right and depth are layout only: they mean nothing"; depth is the namespace row. The line now says what left-right and depth are. ivt was regenerated with its generator command; the catalogue pages (git-ignored, their cones are not kept) with `py -3 tools/world_audit.py refresh-info`, which rewrites only that line and refuses any other byte change.
- **FLT's scene.** `topology/atlas.json` measures flt from a closure (`closure:PNat.pow_add_pow_ne_pow`), so the atlas had no scene for it and `#/world/flt?raid=1` said "This catalogue world has no mapped places." `closureScenes` in `web/world3d/atlas.js` gives such a world its scene file (`topology/flt-world-3d.json`); the atlas numbers stay those of the closure. Tested by `test_every_raid_map_world_opens_a_scene` in `world/test_world3d.py`.
- The Key's Places row counts the places drawn, as Map facts does (a ring world's `places` also counts its hidden district anchors).

**Atlas roads no longer vanish when zooming in** (28.11). `AtlasFrame` kept the nearest 1,536 items in one bounded heap shared by worlds, roads and the preview points of the three nearest worlds. Zoomed in, the preview points (all near the middle of the view) pushed the roads out as soon as a preview loaded: at the Pythagorean theorem, zoom ×4, 83 of the 289 roads in view were kept (and 11 of 56 worlds). Worlds and roads now have their own budget (`ATLAS_BUDGET`, 1,536; the catalogue atlas has 1,223 of them, so all fit) and preview points another (`ATLAS_POINT_BUDGET`, 1,536); a frame draws at most 3,072 instances. A road crossing the view with both ends off-screen is kept (clipped against the view, distance to the segment). Tested by `checkAtlasRoadBudget` in `renderer.js` (synthetic, run with the atlas vectors) and `test_atlas_roads_survive_loaded_previews` in `world/test_world3d.py` (the real atlas and scenes).

**Rules**
- **The viewer becomes a module.** `web/world3d/index.html` today does all its own setup. MR-0052 moves that setup into `mount(root, params)` and `unmount()`. The old page becomes a thin wrapper that calls `mount`, so old links keep working.
- **One WebGL context.** It is kept while moving between the atlas and worlds, so the fold-in (MR-0032) works between screens.
- **Saves are local** (browser storage, try/catch) and hold:
  - lesson progress;
  - the last screen and place;
  - settings (World detail among them).

  Start over clears the first two (and the "working on it" marks); the settings stay.

  Nothing else lives in the browser. Proofs, demos and logs are files written by the local server (§4).
- **Old links redirect.** `web/world3d/?scene=ivt&layout=compass` keeps working as it is, and offers "Open in the game".

## 3. The proving loop (the raid made playable)

1. **Raid board.** It lists the quests ordered by impact (MR-0011, MR-0012).
2. **Quest card** (MR-0054 data, MR-0056 screen):
   - the statement as Lean writes it, and the readable form if MR-0018 checked it;
   - the file and line at the pinned commit;
   - the blueprint text and label, if the project's blueprint names this declaration;
   - what it may use: the ready places in its foundation;
   - what it unlocks: the places standing on it, and its place on the critical path;
   - for an outside project (FLT): that project's own link (§6), and "this is the FLT project's open work".
3. **Workbench** (MR-0056): our own small editor; no editor library.
   - **Code.** The quest's file is shown with the statement locked; only the proof is edited.
   - **Lean help.** Line numbers, Lean symbol input (`\to` → `→`, from our own table), simple colouring, error marks, and the goal at the cursor.
   - **Notes.** A notes pane in LaTeX, for computations and the argument in the player's words.
   - **Check:** the server compiles in the sandbox (§4) and answers with messages and goals.
   - **Typeset notes:** TeX Live renders the notes as a page.
   - **Make video:** Manim renders a scene (§5).
4. **Accepted.** A check passes when all of these hold:
   - the file compiles;
   - the target has no `sorry`;
   - its axioms are within `propext`, `Classical.choice` and `Quot.sound`;
   - its statement is byte-identical to the quest's.
5. **Saved** (MR-0057). The player declares the **run category**: Human, AI-assisted or Automated (design note D3). The server then writes:
   - a log entry (`mathrpg-log`, hash-chained, with the category);
   - the session's demo (`mathrpg-demo/1`): edits, checks and witnesses. Keystrokes and timing are still never recorded;
   - a **LaTeX write-up** and its PDF: the statement, the player's notes, the Lean proof as a listing, and a verification appendix (Lean version, pin, axioms, hashes).

   The write-up says plainly: "Only the Lean proof is machine-checked; the notes are the author's text."
6. **Journal.** The saved proof, its demo, its PDF and its videos appear in the journal and on the map: the quest's scaffolding comes down on this player's map.
7. **Send upstream** (MR-0059): for FLT, a patch and a pull-request text the player submits themself (§6).

## 4. The local game server and the sandbox compile

A small server in Python's standard library runs **on the player's own machine** (here: the reference sandbox, a WSL distribution), never on our servers (`design/claiming.md` §4). It:
- serves the game;
- runs Lean, TeX and Manim jobs;
- writes the player's files under `play-data/` (git-ignored).

Windows reaches it at `127.0.0.1`. It runs only while someone plays or tests, like `tools/serve.py`.

**Lean code is code.** `#eval`, `run_cmd` and macros run arbitrary programs while a file is checked. So the compile service (MR-0055):
- runs every check as a separate unprivileged user, `mathrpg-check`, with:
  - no network (an nft rule by user id);
  - a fresh temporary copy of the one edited file;
  - read-only Mathlib and FLT builds;
  - a time limit and a memory limit;
- runs one job at a time (the one-Lean-process rule), with a visible queue;
- accepts the edited proof only. The server puts the statement back from the quest and checks its bytes.

This changes the sandbox's users and its firewall, which is gate 2. MR-0055 is a draft until it is approved.

**API** (fixed now, so MR-0056 can build against a fake):

| Route | Purpose |
|---|---|
| `POST /api/check` | `{quest, proof, cursor}` → `{job}` |
| `GET /api/job/<id>` | `{state: queued\|running\|done, messages: [{line, col, severity, text}], goal, verdict: {compiles, sorry, axioms, statement_ok, accepted}}` |
| `POST /api/notes/render` | `{tex}` → `{job}`; the result is a PDF and one SVG per page |
| `POST /api/video` | `{spec}` → `{job}`; the result is an mp4 and its manifest |
| `POST /api/save` | `{quest, category}` → `{log_entry, demo, writeup_pdf}` |
| `POST /api/witness` | `{head}` → `{at}` (demo-1 §4) |

### 4a. Played on the web: where does Lean run? (23.11)

The game is played in the browser and players install nothing. A browser cannot set up WSL, and the browser cannot hold Mathlib's build either: it is several gigabytes. So **everything except the check runs in the browser, from static files**:
- the map, the cards, the lessons and the encounters;
- the editor and the notes source;
- the journal's local copy.

**Check**, **Typeset** and **Make video** go to a **check provider**. A check provider is the same program as §4, behind the same API (`play-api-1`), and it can run in three places:

| Provider | Who runs it | Isolation |
|---|---|---|
| **Local helper** | a player who installs it (researchers, our own machines) | the player's own; on Windows, WSL with `mathrpg-check` as in MR-0055 |
| **Hosted** | not offered: the public demo runs no service of its own and takes no payment (25.11.2026) | would need per-check containers without network and quotas, and its own decision |
| **Institutional** | a university or a class | their own servers, same program |

The game lets the player choose the provider in the settings, like the registry (`design/claiming.md` §4). The check result does not depend on the provider: the same Lean, Mathlib and FLT pins give the same verdict, and anyone can repeat it.

The hosted provider is the one place where Lean runs on our servers. It needs its own task: container isolation stronger than a Unix user (for example gVisor or microVMs), quotas, and abuse limits. It also needs a decision on money and hosting (gates 3 and 2). MR-0055 builds the program and the local helper first.

## 5. LaTeX and Manim on command, inside the workbench

They run when asked, by command, inside the workbench and in the saved proof.

- **Notes in LaTeX.**
  - The player writes LaTeX; "Typeset" renders it with TeX Live in the sandbox (no shell escape, time limit) to PDF, plus SVG pages for the preview.
  - No browser maths library is needed.
- **Videos with Manim.** The player does not write Manim Python: that would be arbitrary code. They write or choose a **scene spec** (`mathrpg-scene/1`, MR-0026), extended in MR-0058 with an **argument scene**:
  - a sequence of TeX steps;
  - each step has a caption and a transform (write, replace a term, highlight).

  Ready-made scenes are also offered: the quest's card scene, and a replay of the player's proof steps from the demo. Renders run one at a time in the sandbox (MR-0027 path, TeX in MathTex from MR-0039).
- **In the saved proof.** The write-up's `.tex` is produced on save (MR-0057), so every accepted proof has a human-readable source next to the Lean code. Videos the player made are listed in the demo's attachments by hash.

## 6. Outside projects: FLT

The FLT quests are open work of the FLT project (Imperial College London, Kevin Buzzard and collaborators), on its own GitHub repository. Our board must not look like a second place to claim that work.

- **On the quest card:**
  - the FLT repository and the file at our pin;
  - the blueprint entry when one exists;
  - one line: "The FLT project coordinates this work itself; read its contributing guide before starting".
- **Linking to the FLT project's own issue or claim page.**
  - This needs data we do not have offline. Reading their issue list is a network fetch from GitHub, so it waits for a decision.
  - Until then the card links to the repository's issues page, not to a guessed issue.
- **Sending a proof** (MR-0059):
  - the workbench exports a `git format-patch` against the FLT pin, plus a pull-request text (statement, what it closes, the run category, the check summary);
  - the player opens the pull request themself, under their own account;
  - the game never posts anywhere.
  - Built in MR-0059: `POST /api/upstream/patch` (`server/upstream.py`, play-api-1 §8). The author name and email are what the player types in; the patch changes the proof only; the pull-request text is made from data and links the contributing guide.
- **The pin moves.** FLT changes quickly. Before a patch is offered, the server checks whether the quest still exists at the newest FLT commit we have (in a local mirror; nothing is fetched). It says so when the pin is old. The answer is one of: "still open", "closed upstream", "moved", "the patch does not apply".

## 7. Claiming

**Decided on 23.11.2026: see `design/claiming.md`.** In short: a claim is a public declaration, not a lock; credit needs a prior declaration; declarations lapse after 60 days without an attempt; routes earn credit; committees settle disputes. The options below are kept as the discussion that led there.

Real claiming needs a deep discussion and a decision first, because this is where the main output will be made.

What we have:
- the log already orders contributions by the server's witness times (`contrib.py priority`, MR-0036);
- demos cannot be back-dated.

What we do not have:
- accounts;
- a shared server;
- moderation.

**Options**

| | How it works | For | Against |
|---|---|---|---|
| **A. No claims, open race** | Anyone works on anything. The first accepted proof, by witness time, closes the quest. | Simple; nothing to moderate. | Duplicated effort on big quests; the second finisher feels robbed. |
| **B. Exclusive lock with expiry** | A claim locks a quest for N days, renewed by showing progress (witnessed checks). | No duplicated work; close to assigning an issue to one person. | Squatting; needs accounts, renewals and disputes. |
| **C. Soft presence, open race, routes count** | "Working on it" is visible (who, since when, last witnessed check), but locks nothing. The first accepted proof closes the quest. Later different proofs are recorded as **routes** (MR-0005), with their own credit. | Collaboration can start ("you are both on this, team up?"); mathematics values second proofs; nothing to squat. | Still needs accounts and a shared server to show presence. |
| **D. Parties** | A team claims as one: one shared workbench and one demo with several members (log-1 already has members). | Real collaborative proofs; good for teaching (assignments). | Most to build; credit inside a team must be declared (CRediT roles from MR-0037). |

**The recommendation to discuss**

- **Outside projects:** their own mechanism always. The game shows their claim state when it can read it, and never claims on their behalf.
- **Our own quests:** C first, with D later for teams and classes. B only for quests that are expensive to duplicate, and only with expiry and witnessed progress.

**Open questions**

1. Is credit only for the first accepted proof, or also for later different routes?
2. Is the presence of a player public, visible to members, or visible only to a party?
3. How long before an unrenewed claim or presence lapses?
4. Who settles a dispute? The log is evidence, never a verdict (D5).
5. Does a class assignment hide others' proofs until a deadline?

Until this is decided, the loop is single-player and local:
- "claim" becomes "working on it on this device";
- nothing is shared.

## 8. Order

| Step | Task | Who | Depends |
|---|---|---|---|
| 1 | this note, approved | maintainers | |
| 2 | MR-0052 the shell, routes, menu, settings, help, viewer as a module | codex | |
| 3 | MR-0054 quest card data for the FLT raid | claude | |
| 4 | MR-0055 the local game server and sandbox compile (gate 2) | claude-desktop | |
| 5 | MR-0056 quest card screen and the workbench editor | codex | MR-0052, MR-0054, MR-0055 (API fake until then) |
| 6 | MR-0057 save: run category, demo, log, LaTeX write-up, journal data | claude | MR-0055 |
| 7 | MR-0058 LaTeX and Manim on command in the workbench, argument scenes | codex | MR-0056, MR-0057 |
| 8 | MR-0053 lessons, including a first proof on a training quest | codex | MR-0052, MR-0056 |
| 9 | MR-0059 sending a proof upstream (FLT patch and pull-request text) | claude | MR-0057 |
| done | MR-0051 the claiming decision (`design/claiming.md`) | maintainers, claude-desktop | |
| any time | MR-0060 the registry protocol (`registry-1`) and a portable reference registry | claude-desktop | MR-0051 |
| then | MR-0048 → MR-0049 → MR-0050: the large atlas, inside the shell | | MR-0052 |

MR-0047 (logical complexity) is data only and can run alongside.

The Borel world is deferred (23.11).
