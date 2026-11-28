"use strict";

/**
 * Half-block pixel packing: two vertical pixels per character cell using ▀, ▄, █.
 *
 * Pure functions from a 2D grid of colour values (strings or null) to cell grids
 * of `{ ch, fg, bg }`. No libraries, deterministic, geometry/pixels only.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.halfblock = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const UPPER_HALF = "▀";
  const LOWER_HALF = "▄";
  const FULL_BLOCK = "█";

  function normalizePixel(pixel, emptyBg) {
    if (pixel === null || pixel === undefined || pixel === "") return null;
    if (emptyBg !== null && pixel === emptyBg) return null;
    return String(pixel);
  }

  /**
   * Pack a 2D grid of pixel colours (height H, width W) into ceil(H / 2) x W cells.
   * Each cell is `{ ch, fg, bg }` where `ch` is one of " ", "▀", "▄", "█".
   */
  function renderHalfBlocks(pixels, options = {}) {
    const emptyBg = options.emptyBg !== undefined ? options.emptyBg : null;
    const height = pixels.length;
    const width = height === 0 ? 0 : Math.max(...pixels.map(row => row.length));
    const cellRows = Math.ceil(height / 2);
    const out = [];

    for (let r = 0; r < cellRows; r++) {
      const topRow = pixels[r * 2] || [];
      const botRow = pixels[r * 2 + 1] || [];
      const row = [];
      for (let c = 0; c < width; c++) {
        const top = normalizePixel(topRow[c], emptyBg);
        const bot = normalizePixel(botRow[c], emptyBg);
        if (top === null && bot === null) {
          row.push({ ch: " ", fg: null, bg: emptyBg });
        } else if (top !== null && bot === null) {
          row.push({ ch: UPPER_HALF, fg: top, bg: emptyBg });
        } else if (top === null && bot !== null) {
          row.push({ ch: LOWER_HALF, fg: bot, bg: emptyBg });
        } else if (top === bot) {
          row.push({ ch: FULL_BLOCK, fg: top, bg: top });
        } else {
          row.push({ ch: UPPER_HALF, fg: top, bg: bot });
        }
      }
      out.push(row);
    }
    return out;
  }

  /**
   * Extract plain character lines (`string[]`) from a half-block cell grid.
   */
  function cellsToLines(cells) {
    return cells.map(row => row.map(cell => cell.ch).join(""));
  }

  /**
   * Merge adjacent cells with identical `fg` and `bg` into `{ text, fg, bg }` runs per row.
   */
  function cellsToRuns(cells) {
    return cells.map(row => {
      const runs = [];
      for (let c = 0; c < row.length; c++) {
        const cell = row[c];
        const prev = runs.length > 0 ? runs[runs.length - 1] : null;
        if (prev && prev.fg === cell.fg && prev.bg === cell.bg) {
          prev.text += cell.ch;
        } else {
          runs.push({ text: cell.ch, fg: cell.fg, bg: cell.bg });
        }
      }
      return runs;
    });
  }

  return Object.freeze({
    UPPER_HALF,
    LOWER_HALF,
    FULL_BLOCK,
    renderHalfBlocks,
    cellsToLines,
    cellsToRuns,
  });
});
