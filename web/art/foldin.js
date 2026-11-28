"use strict";

/**
 * Fold-in and fold-out realm transition for ASCII frames (pure functions, deterministic).
 *
 * Visual decision 3A (21.11):
 * - Entering a realm keeps the realm's own places (`keepMask`) where they are in every frame;
 *   the camera never jumps.
 * - All other cells fade through the ramp toward blank and slide outward from the centre of
 *   `keepMask` by at most one cell per frame.
 * - `foldOut` is the exact reverse of `foldIn`.
 */
(function (root, factory) {
  const rampMod =
    typeof require === "function"
      ? require("./ramp.js")
      : root && root.MathRPGArt && root.MathRPGArt.ramp;
  const api = factory(rampMod);
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.foldin = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (rampMod) {
  const DEFAULT_FADE_RAMP = rampMod ? rampMod.ASCII_RAMP : " .:-=+*#%@";
  const BLOCK_FADE_RAMP = " " + (rampMod ? rampMod.BLOCK_RAMP : "░▒▓█");

  function normalizeFrame(frame) {
    if (!Array.isArray(frame) || frame.length === 0) return { rows: 0, cols: 0, grid: [] };
    const raw = frame.map(row => (typeof row === "string" ? Array.from(row) : Array.from(row).map(ch => String(ch)[0] || " ")));
    const cols = raw.reduce((max, r) => (r.length > max ? r.length : max), 0);
    const grid = raw.map(row => {
      const padded = new Array(cols);
      for (let c = 0; c < cols; c++) {
        padded[c] = c < row.length ? row[c] : " ";
      }
      return padded;
    });
    return { rows: grid.length, cols, grid };
  }

  function isMaskTruthy(value) {
    if (typeof value === "boolean") return value;
    if (typeof value === "number") return value !== 0 && !Number.isNaN(value);
    if (typeof value === "string") {
      return value !== "" && value !== " " && value !== "." && value !== "0";
    }
    return Boolean(value);
  }

  function normalizeMask(keepMask, rows, cols) {
    const mask = Array.from({ length: rows }, () => new Array(cols).fill(false));
    if (!Array.isArray(keepMask)) return mask;
    for (let r = 0; r < rows && r < keepMask.length; r++) {
      const row = typeof keepMask[r] === "string" ? Array.from(keepMask[r]) : keepMask[r];
      if (!row) continue;
      for (let c = 0; c < cols && c < row.length; c++) {
        mask[r][c] = isMaskTruthy(row[c]);
      }
    }
    return mask;
  }

  /**
   * Arithmetic centroid `{ row, col }` of all kept cells in `keepMask`.
   * Falls back to the frame's geometric centre if `keepMask` has no kept cells.
   */
  function maskCentre(keepMask) {
    if (!Array.isArray(keepMask) || keepMask.length === 0) return { row: 0, col: 0 };
    const rows = keepMask.length;
    const cols = keepMask.reduce((max, r) => {
      const len = typeof r === "string" ? Array.from(r).length : (r ? r.length : 0);
      return len > max ? len : max;
    }, 0);
    const mask = normalizeMask(keepMask, rows, cols);
    let sumR = 0;
    let sumC = 0;
    let count = 0;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (mask[r][c]) {
          sumR += r;
          sumC += c;
          count++;
        }
      }
    }
    if (count === 0) {
      return { row: (rows - 1) / 2, col: (cols - 1) / 2 };
    }
    return { row: sumR / count, col: sumC / count };
  }

  /**
   * Position of a non-kept cell `(r0, c0)` at frame index `stepIndex >= 0`, sliding
   * outward from `centre` along the unit radial vector (at most 1 cell per frame in
   * both row and column).
   */
  function cellStepPosition(r0, c0, centre, stepIndex) {
    if (stepIndex <= 0) return { row: r0, col: c0 };
    const dr = r0 - centre.row;
    const dc = c0 - centre.col;
    const len = Math.hypot(dr, dc);
    let vr;
    let vc;
    if (len === 0) {
      vr = -1;
      vc = 0;
    } else {
      vr = dr / len;
      vc = dc / len;
    }
    return {
      row: r0 + Math.round(vr * stepIndex),
      col: c0 + Math.round(vc * stepIndex),
    };
  }

  function charStrength(ch, ramp) {
    if (ch === " ") return 0;
    const idx = ramp.indexOf(ch);
    if (idx > 0) return idx / (ramp.length - 1);
    const bIdx = BLOCK_FADE_RAMP.indexOf(ch);
    if (bIdx > 0) return bIdx / (BLOCK_FADE_RAMP.length - 1);
    return 0.65;
  }

  /**
   * Fade a single character toward blank `" "` along `ramp` for `progress` in [0, 1].
   * At progress <= 0 returns `ch` untouched; at progress >= 1 returns `" "`.
   */
  function fadeChar(ch, progress, ramp = DEFAULT_FADE_RAMP) {
    if (ch === " " || progress >= 1) return " ";
    if (progress <= 0) return ch;
    const remaining = 1 - progress;
    const idx = ramp.indexOf(ch);
    if (idx > 0) {
      const nextIdx = Math.round(idx * remaining);
      return nextIdx <= 0 ? " " : ramp[nextIdx];
    }
    if (ramp === DEFAULT_FADE_RAMP) {
      const bIdx = BLOCK_FADE_RAMP.indexOf(ch);
      if (bIdx > 0) {
        const nextIdx = Math.round(bIdx * remaining);
        return nextIdx <= 0 ? " " : BLOCK_FADE_RAMP[nextIdx];
      }
    }
    const startIdx = Math.max(1, Math.round((ramp.length - 1) * 0.65));
    const nextIdx = Math.round(startIdx * remaining);
    return nextIdx <= 0 ? " " : ramp[nextIdx];
  }

  /**
   * Generate `steps` ASCII frames transitioning from `frameA` into the realm defined
   * by `keepMask`. Kept cells stay unchanged in every frame; other cells fade through
   * the ramp toward blank and slide outward from `keepMask`'s centre by at most one
   * cell per frame.
   */
  function foldIn(frameA, keepMask, steps, options = {}) {
    if (!Number.isInteger(steps) || steps < 1) {
      throw new RangeError("steps must be a positive integer");
    }
    const { rows, cols, grid } = normalizeFrame(frameA);
    if (rows === 0 || cols === 0) {
      return Array.from({ length: steps }, () => []);
    }

    const ramp = options.ramp !== undefined ? options.ramp : DEFAULT_FADE_RAMP;
    if (typeof ramp !== "string" || ramp.length < 2) {
      throw new Error("ramp must be a string of at least 2 characters");
    }

    const mask = normalizeMask(keepMask, rows, cols);
    const centre = maskCentre(mask);
    const frames = [];

    for (let t = 0; t < steps; t++) {
      const progress = steps === 1 ? 1 : t / (steps - 1);
      const out = Array.from({ length: rows }, () => new Array(cols).fill(" "));
      const strength = Array.from({ length: rows }, () => new Array(cols).fill(-1));

      // Place moving, fading non-kept cells first.
      if (progress < 1) {
        for (let r = 0; r < rows; r++) {
          for (let c = 0; c < cols; c++) {
            if (mask[r][c]) continue;
            const ch = grid[r][c];
            if (ch === " ") continue;
            const faded = fadeChar(ch, progress, ramp);
            if (faded === " ") continue;
            const pos = cellStepPosition(r, c, centre, t);
            if (pos.row < 0 || pos.row >= rows || pos.col < 0 || pos.col >= cols) continue;
            if (mask[pos.row][pos.col]) continue;
            const s = charStrength(faded, ramp);
            if (s > strength[pos.row][pos.col]) {
              strength[pos.row][pos.col] = s;
              out[pos.row][pos.col] = faded;
            }
          }
        }
      }

      // Kept cells always remain unchanged at their original positions.
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          if (mask[r][c]) {
            out[r][c] = grid[r][c];
          }
        }
      }

      frames.push(out.map(row => row.join("")));
    }

    return frames;
  }

  /**
   * Exact reverse of `foldIn`.
   * Accepts either:
   * - `foldOut(frames)` where `frames` is the output of `foldIn(...)`, OR
   * - `foldOut(frameA, keepMask, steps, options)` directly.
   */
  function foldOut(framesOrFrameA, keepMask, steps, options) {
    if (keepMask === undefined) {
      if (!Array.isArray(framesOrFrameA)) {
        throw new TypeError("foldOut(frames) expects an array of frames");
      }
      return framesOrFrameA.slice().reverse().map(frame => (Array.isArray(frame) ? frame.slice() : frame));
    }
    return foldIn(framesOrFrameA, keepMask, steps, options).reverse();
  }

  return Object.freeze({
    DEFAULT_FADE_RAMP,
    BLOCK_FADE_RAMP,
    maskCentre,
    cellStepPosition,
    fadeChar,
    foldIn,
    foldOut,
  });
});
