"use strict";

/**
 * Fixture and determinism runner for web/art/*.js.
 *
 *     node web/art/run_fixtures.js
 *
 * Standard Node built-ins only; no external packages.
 */
const assert = require("assert");
const fs = require("fs");
const path = require("path");

const ramp = require("./ramp.js");
const halfblock = require("./halfblock.js");
const braille = require("./braille.js");
const iso = require("./iso.js");
const scenery = require("./scenery.js");
const fog = require("./fog.js");
const foldin = require("./foldin.js");

const FIXTURES_DIR = path.join(__dirname, "fixtures");

function loadFixture(filename) {
  const fullPath = path.join(FIXTURES_DIR, filename);
  return JSON.parse(fs.readFileSync(fullPath, "utf8"));
}

function main() {
  let fixturesChecked = 0;
  let assertions = 0;

  // 1. Dithered gradient fixture (ramp.js)
  {
    const fx = loadFixture("dithered_gradient.json");
    for (const c of fx.cases) {
      const fn = ramp[c.fn];
      assert.strictEqual(typeof fn, "function", `missing ramp.${c.fn}`);
      const snapshot = JSON.stringify(c.grid);
      const actual = fn(c.grid, c.ramp);
      assert.deepStrictEqual(actual, c.expected, `${fx.name}/${c.id} mismatch`);
      assert.strictEqual(JSON.stringify(c.grid), snapshot, `${fx.name}/${c.id} mutated input grid`);
      assertions++;
    }
    fixturesChecked++;
  }

  // 2. Half-block bands fixture (halfblock.js)
  {
    const fx = loadFixture("halfblock_bands.json");
    const cells = halfblock.renderHalfBlocks(fx.input.pixels, fx.input.options);
    assert.deepStrictEqual(cells, fx.expectedCells, `${fx.name} cells mismatch`);
    const lines = halfblock.cellsToLines(cells);
    assert.deepStrictEqual(lines, fx.expectedLines, `${fx.name} lines mismatch`);
    for (const row of cells) {
      for (const cell of row) {
        assert.ok(
          cell.ch === " " || cell.ch === "▀" || cell.ch === "▄" || cell.ch === "█",
          `unexpected halfblock glyph: ${cell.ch}`
        );
      }
    }
    assertions += 2;
    fixturesChecked++;
  }

  // 3. Braille parabola fixture (braille.js)
  {
    const fx = loadFixture("braille_parabola.json");
    const actual = braille.plotPoints(fx.input.points, fx.input.options);
    assert.deepStrictEqual(actual, fx.expected, `${fx.name} mismatch`);
    assertions++;
    fixturesChecked++;
  }

  // 4. Three-pillar isometric relief fixture (iso.js)
  {
    const fx = loadFixture("iso_three_pillars.json");
    const actual = iso.renderIsoRelief(fx.input.pillars, fx.input.options);
    assert.deepStrictEqual(actual, fx.expected, `${fx.name} mismatch`);
    // Z-buffer must produce the exact same relief regardless of pillar input order.
    const reversed = iso.renderIsoRelief([...fx.input.pillars].reverse(), fx.input.options);
    assert.deepStrictEqual(reversed, fx.expected, `${fx.name} order-independence mismatch`);
    assertions += 2;
    fixturesChecked++;
  }

  // 5. Seeded scenery strip fixture (scenery.js)
  {
    const fx = loadFixture("scenery_strip.json");
    const first = scenery.sceneryStrip(fx.input.width, fx.input.options);
    const second = scenery.sceneryStrip(fx.input.width, fx.input.options);
    assert.deepStrictEqual(first, fx.expected, `${fx.name} first run mismatch`);
    assert.deepStrictEqual(second, first, `${fx.name} same seed did not repeat`);

    const otherOpts = Object.assign({}, fx.input.options, { seed: fx.input.otherSeed });
    const other = scenery.sceneryStrip(fx.input.width, otherOpts);
    assert.notDeepStrictEqual(other, first, `${fx.name} different seed produced identical scenery`);
    assertions += 3;
    fixturesChecked++;
  }

  // 6. Distance-based fog field fixture (fog.js)
  {
    const fx = loadFixture("fog_distance.json");
    const gridSnap = JSON.stringify(fx.input.grid);
    const distSnap = JSON.stringify(fx.input.distances);

    const actual = fog.fogField(fx.input.grid, fx.input.distances, fx.input.options);
    assert.deepStrictEqual(actual, fx.expected, `${fx.name} unjittered mismatch`);
    assert.strictEqual(JSON.stringify(fx.input.grid), gridSnap, `${fx.name} mutated input grid`);
    assert.strictEqual(JSON.stringify(fx.input.distances), distSnap, `${fx.name} mutated distances`);

    const baseDensity = fog.fogDensityGrid(fx.input.grid, fx.input.distances, fx.input.options);
    const jittered1 = fog.fogField(fx.input.grid, fx.input.distances, fx.jittered.options);
    const jittered2 = fog.fogField(fx.input.grid, fx.input.distances, fx.jittered.options);
    assert.deepStrictEqual(jittered1, fx.jittered.expected, `${fx.name} jittered mismatch`);
    assert.deepStrictEqual(jittered2, jittered1, `${fx.name} jitter same seed did not repeat`);
    assert.notDeepStrictEqual(jittered1, actual, `${fx.name} jitter did not break up straight edges`);

    // Seeded jitter must never change any cell's density class or touch formalised places.
    const testSeeds = [fx.jittered.options.seed, fx.jittered.otherSeed, "42", "999"];
    for (const seed of testSeeds) {
      const jOut = fog.fogField(fx.input.grid, fx.input.distances, { seed, jitter: true });
      for (let r = 0; r < baseDensity.length; r++) {
        for (let c = 0; c < baseDensity[r].length; c++) {
          assert.strictEqual(
            fog.charToDensityClass(jOut[r][c]),
            baseDensity[r][c],
            `${fx.name} jitter seed=${seed} changed density class at (${r},${c})`
          );
          const cellId = fx.input.grid[r][c];
          if (cellId !== null && fx.input.distances[cellId] === 0) {
            assert.strictEqual(
              jOut[r][c],
              cellId[0],
              `${fx.name} jitter seed=${seed} modified formalised place at (${r},${c})`
            );
          }
        }
      }
    }

    const otherJittered = fog.fogField(fx.input.grid, fx.input.distances, {
      seed: fx.jittered.otherSeed,
      jitter: true,
    });
    assert.notDeepStrictEqual(
      otherJittered,
      jittered1,
      `${fx.name} different jitter seed produced identical output`
    );

    // Formalised place directly adjacent to distance-3 place stays untouched; Map supported.
    const adjGrid = [["P", "Q", null]];
    const adjDist = new Map([["P", 0], ["Q", 3]]);
    assert.deepStrictEqual(fog.fogField(adjGrid, adjDist, { jitter: false }), ["P▓▒"]);

    assertions += 6;
    fixturesChecked++;
  }

  // 7. Fold-in / fold-out transition fixture (foldin.js)
  {
    const fx = loadFixture("foldin_frames.json");
    const frameSnap = JSON.stringify(fx.input.frameA);
    const maskSnap = JSON.stringify(fx.input.keepMask);

    const frames = foldin.foldIn(fx.input.frameA, fx.input.keepMask, fx.input.steps);
    assert.strictEqual(frames.length, fx.input.steps, `${fx.name} frame count mismatch`);
    assert.deepStrictEqual(frames, fx.expected, `${fx.name} frames mismatch`);
    assert.strictEqual(JSON.stringify(fx.input.frameA), frameSnap, `${fx.name} mutated frameA`);
    assert.strictEqual(JSON.stringify(fx.input.keepMask), maskSnap, `${fx.name} mutated keepMask`);

    // Cells in keepMask stay unchanged in every frame; non-kept cells finish blank.
    const rows = fx.input.frameA.length;
    const cols = fx.input.frameA[0].length;
    for (let t = 0; t < frames.length; t++) {
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          if (fx.input.keepMask[r][c]) {
            assert.strictEqual(
              frames[t][r][c],
              fx.input.frameA[r][c],
              `${fx.name} kept cell (${r},${c}) changed at frame ${t}`
            );
          }
        }
      }
    }
    const lastFrame = frames[frames.length - 1];
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (!fx.input.keepMask[r][c]) {
          assert.strictEqual(
            lastFrame[r][c],
            " ",
            `${fx.name} non-kept cell (${r},${c}) did not fade to blank`
          );
        }
      }
    }

    // Non-kept cells move outward from keepMask centre by at most one cell per frame.
    const centre = foldin.maskCentre(fx.input.keepMask);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (fx.input.keepMask[r][c] || fx.input.frameA[r][c] === " ") continue;
        for (let t = 0; t < fx.input.steps - 1; t++) {
          const p0 = foldin.cellStepPosition(r, c, centre, t);
          const p1 = foldin.cellStepPosition(r, c, centre, t + 1);
          assert.ok(
            Math.abs(p1.row - p0.row) <= 1 && Math.abs(p1.col - p0.col) <= 1,
            `${fx.name} cell (${r},${c}) moved more than 1 cell between frames ${t} and ${t + 1}`
          );
          const d0 = Math.hypot(p0.row - centre.row, p0.col - centre.col);
          const d1 = Math.hypot(p1.row - centre.row, p1.col - centre.col);
          assert.ok(
            d1 >= d0 - 1e-12,
            `${fx.name} cell (${r},${c}) moved inward between frames ${t} and ${t + 1}`
          );
        }
      }
    }

    // foldOut is the exact reverse: foldOut(foldIn(x)) == reversed frames.
    const reversed = frames.slice().reverse();
    const outFromFrames = foldin.foldOut(frames);
    assert.deepStrictEqual(outFromFrames, reversed, `${fx.name} foldOut(foldIn(x)) != reversed`);
    assert.deepStrictEqual(frames, fx.expected, `${fx.name} foldOut mutated input frames`);
    const outDirect = foldin.foldOut(fx.input.frameA, fx.input.keepMask, fx.input.steps);
    assert.deepStrictEqual(outDirect, reversed, `${fx.name} foldOut(frameA, mask, steps) != reversed`);

    assertions += 5;
    fixturesChecked++;
  }

  console.log(`web/art/run_fixtures.js: OK (${fixturesChecked} fixtures, ${assertions} checks passed)`);
}

main();
