# Navigation, console and atlas (design, 28.11.2026)

Status: steps 1–4 built (28–29.11); see section 7. This note follows a playtest of the built demo site. It lists every page, says how
they should link, and proposes an in-game console and a redesigned atlas. Each item is built only after it is
approved.

## 1. Every page today

### Website (`tools/demo_site.py`; every page in English and Turkish under `tr/`)

| Page | Links to |
|---|---|
| `index.html` (home) | the game, manifesto, notes, records, about, copy, privacy, three notes, Mathlib |
| `manifesto.html` | site menu |
| `notes.html` and 7 notes (`notes/<date-slug>/index.html`, `tr.html`) | site menu, each note |
| `records.html` | site menu, three notes, **`game/web/world3d/index.html?scene=rh`** (the old viewer, outside the game shell) |
| `about.html`, `copy.html`, `privacy.html` | site menu, repository |

### Game shell (`game/web/play/index.html`, routes in `web/play/routes.js`)

| Route | Screen | Reached from |
|---|---|---|
| `#/` | title screen: Play, Learn, My work, Settings | trail "Menu" |
| `#/atlas`, `#/world/:id` | atlas, one world | Play, M, gateways |
| `#/raids`, `#/raid/:world`, `#/quest/:world/:name` | raids, a raid board, a quest | atlas raid strip, world raid layer |
| `#/learn` › `#/lessons`, `#/lesson/:id`, `#/encounters`, `#/encounter/:id`, `#/stories`, `#/help`, `#/help/:topic` | Learn and its screens | title screen |
| `#/mywork` › `#/journal`, `#/workbench`, `#/workbench/:world/:name` | My work and its screens | title screen, quest cards |
| `#/settings` | settings | title screen cog |

There are also 214 generated world pages (`game/worlds/*-world-3d.html`) and two older standalone pages
(`game/web/index.html`, `game/web/world3d/index.html`).

## 2. Problems found

1. **Play resumes any screen.** `playHash` (`web/play/routes.js`) returns the last screen unless it is one of
   home, learn, mywork and settings. Workbench, journal, stories, help and lessons count as "places", so Play after
   the workbench opens the workbench again.
2. **The game has no way back to the website.** No page of the game links to `index.html`.
3. **Records skips the shell.** It opens the old viewer page directly, without the trail and the menu.
4. **The aphorism cards are hard to find.** They are under Learn › "Stories and frames". The word "aphorism"
   appears nowhere in the menus, and no map links to the cards about it.
5. **Tab resets the camera.** `Simulation.setMode` (`web/world3d/camera.js`) puts the free-roam eye at a fixed
   point south of the realm's centre, and puts orbit back at the fitted zoom. The pose of the current camera is
   dropped.
6. **The atlas does not explain itself.**
   - The IVT and Reciprocity roads to every world form a fan that hides the rest.
   - The Map facts box covers the map.
   - Positions come from MDS, which has no axes that mean anything.
   - "3D" only tilts the same flat picture.
   - Draw distance only fades a flat map.

## 3. Navigation rules (proposal)

```mermaid
flowchart TD
  subgraph Site
    H[Home] --- M[Manifesto] --- N[Notes and records] --- A[About, copy, privacy]
  end
  subgraph Game
    T[Title screen]
    T --> P[Play: continue on the map]
    T --> L[Learn: lessons, encounters, aphorisms, help]
    T --> B[Lab: workbench, journal]
    T --> S[Settings]
    P --> AT[Atlas] --> W[World] --> R[Raid board] --> Q[Quest]
    Q --> B
    W --> C[Aphorism cards about this map]
    C --> L
  end
  H --> T
  N -->|records: RH| W
  T -.->|new: Site| H
  K[Console, on every game screen] -.-> P & L & B
```

1. **Play continues on the map only.** It resumes the last *map* route (atlas, world, raid, quest) and its view.
   It never resumes Learn, Lab or Help screens. The button says where it goes ("Continue: IVT"), or "Play" on a first
   visit.
2. **Every screen has one way up.** The trail's first part is "Menu". The title screen gets a "Site" link back to
   the home page.
3. **Site links go through the shell.** Records links to `game/web/play/#/world/rh`, not to the old viewer.
4. **"My work" becomes "Lab"** (the lab-folder convention of the research handover): workbench, journal and,
   later, the local lab folder. The name is open for a decision.
5. **Aphorisms are named and linked.**
   - Learn › "Aphorisms and frames".
   - Each world's Map facts gets a line "Claims about this map" that opens the cards for that view.
6. **Leaving a screen keeps its state.** The workbench tab (Lean, Notes, Video) and its text stay in the tab's memory
   until the tab is closed.

## 4. Camera: Tab without a jump

- **Orbit → free roam:** put the eye where the orbit camera is now. The eye sits at
  `center − forward · (2.2 · span · 0.8 / (0.95 · 2.2 · zoom))`, so that the free-roam focal length shows the same
  picture. Keep yaw and pitch.
- **Free roam → orbit:** put the orbit centre on the point the eye looks at, at the current distance, and keep yaw
  and pitch. Do not refit. **Overview** still refits on purpose.
- With smooth motion on, the switch eases over about 0.3 s. With reduced motion, it lands at once.
- **Test:** the screen position of a few chosen places changes by less than a pixel across a switch.

## 5. In-game console

The console opens with the backquote key (`` ` ``) or from Settings. It runs **only our own commands**: a fixed table
of names and functions. It has no `eval`, no JavaScript, no network and no file access. It writes output as text,
never as HTML. Unknown words answer "No such command; type help."

| Command | What it does |
|---|---|
| `help [command]` | list commands, or explain one |
| `go <world>` · `atlas` · `back` · `menu` · `site` | navigate (the same routes as the menus) |
| `find <name>` | search places and worlds (the existing search) |
| `place <name>` | rank, kind, foundations and module of a place, as on its card |
| `chain <name>` | the longest chain below a place, as text |
| `facts` | the current Map facts as text |
| `claims` | the aphorism cards for the current view |
| `camera orbit\|roam` · `layout <name>` · `draw <near\|medium\|far\|unlimited>` · `view 2d\|3d` | view settings |
| `lab <tool>` | print the local command for a lab tool (for example `py -3 -I world/aphorism_lab.py …`), for the player's own terminal or AI assistant; it runs nothing |
| `history` · `clear` | console housekeeping |

**Rules:**
- Commands are read from one table in `web/play/console.js`, and a test lists them.
- Input is split into words; no word is evaluated.
- History lives in the tab's memory only.
- The console is a shortcut, never the only way to do something.

## 6. Atlas from the ground up (proposal; pick before building)

- **What the picture should say first:** which areas of mathematics the worlds belong to, and which worlds share
  foundations.
  - Group worlds into **regions** by dominant area, with labelled region outlines.
  - Inside a region, nearness is the shared-foundations distance.
  - Map facts states this in one line.
- **Roads:**
  - by default, only each world's strongest one or two links;
  - the hub roads (IVT, Reciprocity) and all the roads of a world only when it is selected;
  - a slider for "more roads".
- **2D and 3D are different views:**
  - **2D** is a top-down flat map: no tilt, no fog, no draw distance, labels that never overlap.
  - **3D** gives height a meaning: a disc's height is its result's rank in Mathlib, so deep results stand tall.
    Here perspective, fog and draw distance make sense.
- **Draw distance, only in 3D.** Far discs stay visible as dots; their labels, roads and detail fade. Today the whole
  disc fades, which looks like nothing happens.
- **Panels:** Map facts and the key move to the side panel, collapsed by default. The map is never covered.
- **Tests:** the existing map-text audit (`tools/world_audit.py`), plus one check that 2D and 3D give the same
  positions in the plane.

## 7. Order of work

| Step | Work | Size |
|---|---|---|
| 1 | Play continues on the map; "Site" link; Records through the shell; aphorism names and links | small |
| 2 | Tab without a jump | small |
| 3 | Console with the table above | medium |
| 4 | Atlas regions, roads, 2D/3D, draw distance, panels | built 29.11 (choices below) |

Choices made on 29.11.2026:
- **Regions:** both groupings, chosen in a Regions menu: the folder of the world's own statement (default; folders
  with fewer than four worlds under Other) and today's Mathlib group of most places.
- **Layout:** separate islands; MDS inside each island, islands by the mean distance, spread until none overlap.
- **Height (3D):** the rank of the world's own statement; a thin stem joins the raised disc to its spot on the ground.
- **Roads:** each world's two with the most gateways (hub roads of IVT and Reciprocity not counted), all roads of
  the selected world, and a Roads menu (0, 1, 2, 3, 4, 6 or all per world).
- **Draw distance:** 3D only; far discs dim to 40 % and stay pickable, their names and roads fade.
- **Map facts:** folded at the start on the atlas.
