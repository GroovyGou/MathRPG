"use strict";

/**
 * Distance-based ASCII fog field (pure functions, no libraries, deterministic).
 *
 * Visual grammar rule (design/visual-grammar.md v2, decision 2A):
 * - Shading (light and shade) is geometry only and never encodes a mathematical fact.
 * - Fog density IS a mathematical fact (graph distance to the nearest formalised place),
 *   so it uses the block ramp's density steps `░▒▓` directly, never directional light.
 * - Distance 0 = formalised place (untouched); 1 = `░`; 2 = `▒`; 3+ = `▓`.
 * - Empty cells near fogged places get a falloff up to 2 cells, one density lower per cell.
 * - Seeded jitter (via scenery.js SplitMix64) may soften straight outer edges with fringe
 *   speckles on density-0 empty cells, and NEVER changes any cell's density class.
 */
(function (root, factory) {
  const sceneryMod =
    typeof require === "function"
      ? require("./scenery.js")
      : root && root.MathRPGArt && root.MathRPGArt.scenery;
  const rampMod =
    typeof require === "function"
      ? require("./ramp.js")
      : root && root.MathRPGArt && root.MathRPGArt.ramp;
  const api = factory(sceneryMod, rampMod);
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.fog = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (sceneryMod, rampMod) {
  const FOG_RAMP = rampMod ? rampMod.BLOCK_RAMP.slice(0, 3) : "░▒▓";
  const DENSITY_CHARS = Object.freeze([" ", FOG_RAMP[0], FOG_RAMP[1], FOG_RAMP[2]]);
  const DEFAULT_JITTER_CHAR = "·";
  const DEFAULT_MAX_FALLOFF = 2;
  const DEFAULT_JITTER_CHANCE = 6; // out of 16 nibbles (37.5%)

  function isEmptyCell(cell) {
    return cell === null || cell === undefined || cell === "" || cell === " ";
  }

  function lookupDistance(distances, id, unknownDistance) {
    if (distances instanceof Map) {
      return distances.has(id) ? distances.get(id) : unknownDistance;
    }
    if (distances && typeof distances === "object" && Object.prototype.hasOwnProperty.call(distances, id)) {
      return distances[id];
    }
    return unknownDistance;
  }

  /**
   * Map a graph distance to the nearest formalised place into a density class in {0, 1, 2, 3}.
   * 0 = formalised (clear), 1 = light (`░`), 2 = medium (`▒`), 3+ = heavy (`▓`).
   */
  function distanceToDensity(distance) {
    if (typeof distance !== "number" || Number.isNaN(distance)) return 3;
    if (distance <= 0) return 0;
    if (distance >= 3) return 3;
    return Math.min(3, Math.max(1, Math.round(distance)));
  }

  /**
   * Recover a cell's fog density class in {0, 1, 2, 3} from a rendered character.
   * Any non-fog glyph (space, fringe wisp, or untouched formalised place) has class 0.
   */
  function charToDensityClass(ch) {
    if (ch === FOG_RAMP[0]) return 1;
    if (ch === FOG_RAMP[1]) return 2;
    if (ch === FOG_RAMP[2]) return 3;
    return 0;
  }

  function normalizeGrid(grid) {
    if (!Array.isArray(grid) || grid.length === 0) return { rows: 0, cols: 0, cells: [] };
    const rawRows = grid.map(row => (typeof row === "string" ? Array.from(row) : Array.from(row)));
    const cols = rawRows.reduce((max, r) => (r.length > max ? r.length : max), 0);
    const cells = rawRows.map(row => {
      const padded = new Array(cols);
      for (let c = 0; c < cols; c++) {
        padded[c] = c < row.length ? row[c] : null;
      }
      return padded;
    });
    return { rows: cells.length, cols, cells };
  }

  function resolvePlaceChar(id, r, c, placeChar) {
    if (typeof placeChar === "function") {
      const ch = String(placeChar(id, r, c));
      return ch.length > 0 ? ch[0] : " ";
    }
    if (placeChar && typeof placeChar === "object" && Object.prototype.hasOwnProperty.call(placeChar, id)) {
      const ch = String(placeChar[id]);
      return ch.length > 0 ? ch[0] : " ";
    }
    const str = String(id);
    return str.length > 0 ? str[0] : " ";
  }

  function gridDistance(r1, c1, r2, c2, metric) {
    const dr = Math.abs(r1 - r2);
    const dc = Math.abs(c1 - c2);
    return metric === "manhattan" ? dr + dc : Math.max(dr, dc);
  }

  /**
   * Compute the exact 2D matrix of density classes (0..3) for `grid` and `distances`.
   * Pure and independent of jitter or seed.
   */
  function fogDensityGrid(grid, distances, options = {}) {
    const { rows, cols, cells } = normalizeGrid(grid);
    if (rows === 0 || cols === 0) return [];

    const metric = options.metric === "manhattan" ? "manhattan" : "chebyshev";
    const maxFalloff = options.maxFalloff !== undefined ? Math.max(0, Math.floor(options.maxFalloff)) : DEFAULT_MAX_FALLOFF;
    const unknownDistance = options.unknownDistance !== undefined ? options.unknownDistance : 3;

    const density = Array.from({ length: rows }, () => new Array(cols).fill(0));
    const foggedPlaces = [];

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const cell = cells[r][c];
        if (!isEmptyCell(cell)) {
          const d = distanceToDensity(lookupDistance(distances, cell, unknownDistance));
          density[r][c] = d;
          if (d > 0) {
            foggedPlaces.push({ r, c, d });
          }
        }
      }
    }

    // Empty cells near fogged places receive falloff: up to maxFalloff (2) cells,
    // one density class lower per cell. Place cells are never overwritten by falloff.
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (!isEmptyCell(cells[r][c])) continue;
        let best = 0;
        for (let i = 0; i < foggedPlaces.length; i++) {
          const fp = foggedPlaces[i];
          const dist = gridDistance(r, c, fp.r, fp.c, metric);
          if (dist >= 1 && dist <= maxFalloff) {
            const contrib = fp.d - dist;
            if (contrib > best) best = contrib;
          }
        }
        density[r][c] = best;
      }
    }

    return density;
  }

  function hasFogNeighbor(density, r, c, rows, cols) {
    if (r > 0 && density[r - 1][c] > 0) return true;
    if (r + 1 < rows && density[r + 1][c] > 0) return true;
    if (c > 0 && density[r][c - 1] > 0) return true;
    if (c + 1 < cols && density[r][c + 1] > 0) return true;
    return false;
  }

  /**
   * Render a fog field for a 2D `grid` of place ids / empty cells and a `distances` map.
   * Returns an array of equal-width strings (`string[]`), one per row.
   */
  function fogField(grid, distances, options = {}) {
    const { rows, cols, cells } = normalizeGrid(grid);
    if (rows === 0 || cols === 0) return [];

    const emptyChar = options.emptyChar !== undefined ? String(options.emptyChar)[0] : " ";
    const jitterChar = options.jitterChar !== undefined ? String(options.jitterChar)[0] : DEFAULT_JITTER_CHAR;
    const jitterChance = options.jitterChance !== undefined ? options.jitterChance : DEFAULT_JITTER_CHANCE;
    const useJitter =
      options.jitter !== undefined ? Boolean(options.jitter) : options.seed !== undefined;

    if (FOG_RAMP.indexOf(jitterChar) !== -1) {
      throw new Error("jitterChar must not be one of the fog density steps ░▒▓");
    }

    const density = fogDensityGrid(cells, distances, options);
    let rng = null;
    if (useJitter) {
      if (!sceneryMod || typeof sceneryMod.createRng !== "function") {
        throw new Error("fog.js requires scenery.js for seeded jitter");
      }
      rng = sceneryMod.createRng(options.seed !== undefined ? options.seed : 0n);
    }

    const lines = [];
    for (let r = 0; r < rows; r++) {
      let line = "";
      for (let c = 0; c < cols; c++) {
        const cell = cells[r][c];
        const d = density[r][c];
        if (!isEmptyCell(cell)) {
          line += d === 0 ? resolvePlaceChar(cell, r, c, options.placeChar) : DENSITY_CHARS[d];
        } else if (d > 0) {
          line += DENSITY_CHARS[d];
        } else if (rng && hasFogNeighbor(density, r, c, rows, cols)) {
          // Fringe wisp on a density-0 empty cell adjacent to fog: breaks up straight
          // outer edges while keeping every cell's density class strictly invariant.
          const n = rng.nextNibble();
          line += n < jitterChance ? jitterChar : emptyChar;
        } else {
          line += emptyChar;
        }
      }
      lines.push(line);
    }
    return lines;
  }

  return Object.freeze({
    FOG_RAMP,
    DENSITY_CHARS,
    DEFAULT_JITTER_CHAR,
    distanceToDensity,
    charToDensityClass,
    fogDensityGrid,
    fogField,
  });
});
