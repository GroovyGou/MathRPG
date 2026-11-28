# MathRPG ASCII Art Kit (`web/art/`)

A small, zero-dependency, clean-room JavaScript kit that turns numbers, pixels, points, pillar heights and 64-bit seeds into deterministic text grids.

**Origin and licence.** All algorithms here are classic public techniques from textbooks, papers and Unicode standards (detailed below). Every line of code in this folder is ours, written from scratch with no third-party library, no network access, and no copied art.

**Boundary with the visual grammar (density vs. light).** Per `design/visual-grammar.md` (v1 §1 and v2), **light and shade are geometry only** and never encode a mathematical fact (`ramp.js`, `iso.js`, `scenery.js`). **Fog density is a mathematical fact** — the graph distance to the nearest formalised place — so `fog.js` uses the block ramp's density steps `░▒▓` directly, never directional light and shade. The art layer still never invents facts: callers supply all heights, coordinates, bounds, distances and realm masks.

All seven modules work in Node (`require("./ramp.js")`) and in plain browser `<script>` tags (attaching to `window.MathRPGArt.<name>`). Nothing calls `Math.random`.

---

## Modules

### 1. `ramp.js` — Luminance ramps and dithering
- **Inputs:** A single number or a 2D array (`grid`) of numbers in `[0, 1]`, plus an optional character ramp string.
- **Exports:** `ASCII_RAMP` (`" .:-=+*#%@"`), `BLOCK_RAMP` (`"░▒▓█"`), `BAYER_4X4`, `clamp01`, `sampleRamp(value, ramp)`, `mapRamp(grid, ramp)`, `bayerDither(grid, ramp)`, `errorDiffusionDither(grid, ramp)` (alias `floydSteinbergDither`).
- **Outputs:** A single character (`sampleRamp`) or an array of equal-length strings (`string[]`), one per row. Input grids are never mutated.
- **Techniques (public):** Direct luminance quantization, ordered dithering with the recursive 4×4 Bayer threshold matrix (Bayer, 1973), and Floyd–Steinberg error diffusion (`7/16`, `3/16`, `5/16`, `1/16`; Floyd & Steinberg, 1975).

### 2. `halfblock.js` — Double-vertical-resolution pixel packing
- **Inputs:** A 2D array `pixels` of colour tokens (strings such as `"#E8B85C"` or `null` for empty) and optional `{ emptyBg }`.
- **Exports:** `UPPER_HALF` (`"▀"`), `LOWER_HALF` (`"▄"`), `FULL_BLOCK` (`"█"`), `renderHalfBlocks(pixels, options)`, `cellsToLines(cells)`, `cellsToRuns(cells)`.
- **Outputs:** A `ceil(H / 2) × W` grid of cell objects `{ ch, fg, bg }` where `ch` is one of `" "`, `"▀"`, `"▄"`, `"█"`, plus helpers to extract plain lines or merged `{ text, fg, bg }` runs for HTML rendering.
- **Technique (public):** Standard Unicode Block Elements half-block packing (two vertical pixels per character cell via foreground/background colour pairs).

### 3. `braille.js` — 2×4 subpixel plotting in Unicode Braille
- **Inputs:** Caller-supplied subpixel coordinates (`plotDots`), caller-supplied data points (`plotPoints(points, { cols, rows, xMin, xMax, yMin, yMax, connect })`), or caller-supplied segments (`plotSegments`).
- **Exports:** `BRAILLE_BASE` (`0x2800`), `DOT_BITS`, `createGrid`, `setDot`, `drawLine`, `toLines`, `plotDots`, `plotPoints`, `plotSegments`.
- **Outputs:** An array of `rows` strings of length `cols` drawn from the Unicode Braille Patterns block (`U+2800`..`U+28FF`).
- **Techniques (public):** Unicode Braille 2×4 dot bitmask layout (`0x01, 0x02, 0x04, 0x40` on the left column; `0x08, 0x10, 0x20, 0x80` on the right) and integer Bresenham line rasterization (Bresenham, 1965). Intended for ε-δ pictures: the caller always computes and supplies the points.

### 4. `iso.js` — Z-buffered isometric pillar relief
- **Inputs:** An array of pillar descriptors `{ x, y, height }` (`height >= 0`) and optional `{ scaleX = 2, scaleY = 1, scaleZ = 1, ramp = BLOCK_RAMP, background = " ", light = LIGHT_DIR }`.
- **Exports:** `LIGHT_DIR` (`[-3/13, 4/13, 12/13]`), `NORMALS`, `faceLuminance`, `renderIsoRelief(pillars, options)`.
- **Outputs:** An array of equal-width strings (`string[]`) showing the occluded isometric relief. Pillar heights are never altered.
- **Techniques (public):** Orthographic isometric projection (`u = (X - Y) * scaleX`, `v = (X + Y) * scaleY - Z * scaleZ`), exact per-cell ray–face intersection for top, front-left and side-right faces, an analytical depth buffer (`depth = X + Y + Z`, making output independent of input order), and Lambertian diffuse shading from a fixed upper-left light mapped onto the block ramp `░▒▓█`.

### 5. `scenery.js` — Deterministic 64-bit seeded scenery
- **Inputs:** Strip dimensions (`width`, `height` or `{ seed, skyRows, riverRows, terrainRows }`) and a 64-bit seed (`BigInt`, integer, or numeric string).
- **Exports:** `splitmix64(seed)`, `createRng(seed)`, `sky(width, height, seedOrRng)`, `river(width, height, seedOrRng)`, `terrain(width, height, seedOrRng)`, `sceneryStrip(width, options)`.
- **Outputs:** Arrays of equal-width strings (`string[]`) for starry sky dots (`.` and `+`), clustered river wave bands (`≈` and `~`), and shaded terrain texture (`░`, `▒`, `·`, `,`).
- **Techniques (public):** SplitMix64 (Steele, Lea & Flood, 2014; public domain) implemented in exact unsigned 64-bit `BigInt` arithmetic so the same seed yields identical output on every platform, paired with a two-state Markov wave run for river bands.

### 6. `fog.js` — Distance-based fog field (visual decision 2A)
- **Inputs:** A 2D `grid` of place ids or empty cells, a `distances` map (`placeId → graph distance` to the nearest formalised place; `0` = formalised), and optional `{ seed, jitter, jitterChar, jitterChance, metric, maxFalloff, emptyChar, placeChar }`.
- **Exports:** `FOG_RAMP` (`"░▒▓"`), `DENSITY_CHARS`, `DEFAULT_JITTER_CHAR` (`"·"`), `distanceToDensity`, `charToDensityClass`, `fogDensityGrid`, `fogField(grid, distances, options)`.
- **Outputs:** An array of equal-width strings (`string[]`). Distance `0` renders the place itself untouched; `1` renders `░`, `2` renders `▒`, and `3+` renders `▓`. Empty cells near fogged places receive a falloff of up to 2 cells, one density class lower per cell.
- **Density vs. light rule:** Directional shading (`iso.js`) is light on geometry only and carries no mathematical meaning. Fog density carries a mathematical fact (distance to the nearest formalised place), so it maps distance straight onto the density steps `░▒▓` without light or shade. Optional seeded jitter (from `scenery.js` SplitMix64) adds sparse fringe wisps (`·`) only on density-0 empty cells adjacent to fog, breaking up straight edges without ever changing any cell's density class or touching a formalised place.

### 7. `foldin.js` — Realm fold-in and fold-out transition (visual decision 3A)
- **Inputs:** An ASCII frame (`frameA`, `string[]`), a `keepMask` marking the entering realm's cells, and a positive integer `steps` (plus optional `{ ramp }`).
- **Exports:** `DEFAULT_FADE_RAMP`, `BLOCK_FADE_RAMP`, `maskCentre`, `cellStepPosition`, `fadeChar`, `foldIn(frameA, keepMask, steps, options)`, `foldOut(framesOrFrameA, keepMask, steps, options)`.
- **Outputs:** An array of `steps` ASCII frames (`string[][]`). Cells in `keepMask` remain unchanged at their exact coordinates in every frame so the camera never jumps; all other cells fade monotonically through the ramp toward blank `" "` while sliding outward from the centroid of `keepMask` by at most one cell per frame. `foldOut` returns the exact reversed frame sequence (supporting both `foldOut(foldIn(...))` and `foldOut(frameA, keepMask, steps)`).

### 8. `encounter-scenery.js` — ASCII scenery for the first pack of encounters
- **Format:** Zero-dependency ES module (`export const SCENERY`, plus default export) with no imports outside `web/art/`.
- **Shape:** `SCENERY` is keyed by encounter id (`constant`, `identity`, `linear`, `sum`, `product`). Each entry is `{ lines: string[], width, height, caption }`, sized `58 × 12` (within `60 × 14`), built only from kit characters (box drawing, half blocks, Unicode Braille, and shading `░▒▓█`), plus the `ε/2` band labels in `sum`.
- **Rule:** Pictures are scenery, never proof — no number claiming a δ value is drawn.
- **Scenes:**
  - `constant` — *Still Plain of Height Seven*: flat unbroken horizon at height 7 above the valley road (`f(x) = 7`; every step returns the same level).
  - `identity` — *Straight Mirror Road*: 1:1 diagonal mirror road crossing corner-to-corner through a square ε–δ window (`f(x) = x`).
  - `linear` — *Threefold Stretching Bridge*: steep 3:1 viaduct span climbing through a narrow δ window (`f(x) = 3x`).
  - `sum` — *Road of the Two Allies*: two guardian towers framing the ε band split into two `ε/2` halves, with nested δ windows showing the Prover's narrower threshold (`x² + 3x`).
  - `product` — *Double Gate of the Product*: two coupled portals (`x` mirror arch and `x²` squaring arch) joined by a central multiplication keystone under one lintel (`x · x²` at 2).

---

## Fixtures and tests

- Pinned golden fixtures live in `web/art/fixtures/*.json`:
  - `dithered_gradient.json` (`ramp.js`)
  - `halfblock_bands.json` (`halfblock.js`)
  - `braille_parabola.json` (`braille.js`)
  - `iso_three_pillars.json` (`iso.js`)
  - `scenery_strip.json` (`scenery.js`)
  - `fog_distance.json` (`fog.js`)
  - `foldin_frames.json` (`foldin.js`)
- Run with Node directly:
  ```sh
  node web/art/run_fixtures.js
  ```
- Or via Python's test runner (runs Node when installed, and validates fixtures and source constraints regardless):
  ```sh
  py -3 -I world/test_art.py
  ```
