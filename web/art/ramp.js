"use strict";

/**
 * Luminance ramps and dithering (pure functions, no libraries, deterministic).
 *
 * Techniques (public domain / textbook):
 * - Luminance ramp mapping (ASCII and Unicode shade blocks).
 * - Ordered dithering with a 4x4 Bayer threshold matrix (Bayer, 1973).
 * - Error-diffusion dithering (Floyd & Steinberg, 1975).
 *
 * Geometry and shading only: callers pass grids of numbers in [0, 1].
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.ramp = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const ASCII_RAMP = " .:-=+*#%@";
  const BLOCK_RAMP = "░▒▓█";

  const BAYER_4X4 = Object.freeze([
    Object.freeze([0, 8, 2, 10]),
    Object.freeze([12, 4, 14, 6]),
    Object.freeze([3, 11, 1, 9]),
    Object.freeze([15, 7, 13, 5]),
  ]);

  function clamp01(value) {
    if (typeof value !== "number" || Number.isNaN(value) || value <= 0) return 0;
    if (value >= 1) return 1;
    return value;
  }

  function validateRamp(ramp) {
    if (typeof ramp !== "string" || ramp.length === 0) {
      throw new Error("ramp must be a non-empty string");
    }
    return ramp;
  }

  /**
   * Map a single luminance value in [0, 1] to a character from `ramp`.
   */
  function sampleRamp(value, ramp = ASCII_RAMP) {
    validateRamp(ramp);
    const v = clamp01(value);
    const steps = ramp.length - 1;
    const idx = steps === 0 ? 0 : Math.round(v * steps);
    return ramp[idx];
  }

  /**
   * Map a 2D grid of numbers in [0, 1] directly through a luminance ramp.
   * Returns an array of strings, one per row.
   */
  function mapRamp(grid, ramp = ASCII_RAMP) {
    validateRamp(ramp);
    return grid.map(row => {
      let line = "";
      for (let c = 0; c < row.length; c++) {
        line += sampleRamp(row[c], ramp);
      }
      return line;
    });
  }

  /**
   * Ordered dithering using the 4x4 Bayer threshold matrix on a 2D grid in [0, 1].
   * Returns an array of strings, one per row.
   */
  function bayerDither(grid, ramp = BLOCK_RAMP) {
    validateRamp(ramp);
    const steps = ramp.length - 1;
    return grid.map((row, r) => {
      const bRow = BAYER_4X4[r & 3];
      let line = "";
      for (let c = 0; c < row.length; c++) {
        const v = clamp01(row[c]);
        const threshold = (bRow[c & 3] + 0.5) / 16;
        const idx = steps === 0 ? 0 : Math.min(steps, Math.max(0, Math.floor(v * steps + threshold)));
        line += ramp[idx];
      }
      return line;
    });
  }

  /**
   * Floyd-Steinberg error-diffusion dithering on a 2D grid of numbers in [0, 1].
   * Does not mutate the input grid. Returns an array of strings, one per row.
   */
  function errorDiffusionDither(grid, ramp = BLOCK_RAMP) {
    validateRamp(ramp);
    const rows = grid.length;
    const steps = ramp.length - 1;
    const buf = grid.map(row => row.map(v => clamp01(v)));
    const lines = [];

    for (let r = 0; r < rows; r++) {
      const cols = buf[r].length;
      let line = "";
      for (let c = 0; c < cols; c++) {
        const v = clamp01(buf[r][c]);
        const idx = steps === 0 ? 0 : Math.round(v * steps);
        const quantized = steps === 0 ? 0 : idx / steps;
        const err = v - quantized;
        line += ramp[idx];

        if (c + 1 < cols) buf[r][c + 1] += err * (7 / 16);
        if (r + 1 < rows) {
          const nextRow = buf[r + 1];
          if (c - 1 >= 0 && c - 1 < nextRow.length) nextRow[c - 1] += err * (3 / 16);
          if (c < nextRow.length) nextRow[c] += err * (5 / 16);
          if (c + 1 < nextRow.length) nextRow[c + 1] += err * (1 / 16);
        }
      }
      lines.push(line);
    }
    return lines;
  }

  return Object.freeze({
    ASCII_RAMP,
    BLOCK_RAMP,
    BAYER_4X4,
    clamp01,
    sampleRamp,
    mapRamp,
    bayerDither,
    errorDiffusionDither,
    floydSteinbergDither: errorDiffusionDither,
  });
});
