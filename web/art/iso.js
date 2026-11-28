"use strict";

/**
 * Isometric relief of pillars `(x, y, height)` with an analytical z-buffer.
 *
 * Uses orthographic isometric projection (`u = (X - Y) * scaleX`,
 * `v = (X + Y) * scaleY - Z * scaleZ`, camera depth `X + Y + Z`),
 * exact ray-face intersection for top, front-left and side-right faces,
 * and Lambertian shading from a fixed upper-left light mapped onto the block ramp.
 *
 * Heights are strictly the caller's; this module never modifies them.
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
    root.MathRPGArt.iso = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (rampMod) {
  const DEFAULT_BLOCK_RAMP = rampMod ? rampMod.BLOCK_RAMP : "░▒▓█";

  // Exact rational unit vector pointing toward the fixed upper-left light:
  // (-3)^2 + 4^2 + 12^2 = 9 + 16 + 144 = 169 = 13^2.
  const LIGHT_DIR = Object.freeze([-3 / 13, 4 / 13, 12 / 13]);

  const NORMALS = Object.freeze({
    top: Object.freeze([0, 0, 1]),
    front: Object.freeze([0, 1, 0]),
    side: Object.freeze([1, 0, 0]),
  });

  function sampleBlockRamp(luminance, ramp) {
    if (rampMod) return rampMod.sampleRamp(luminance, ramp);
    const v = luminance <= 0 ? 0 : luminance >= 1 ? 1 : luminance;
    const steps = ramp.length - 1;
    return ramp[steps === 0 ? 0 : Math.round(v * steps)];
  }

  /**
   * Lambertian surface luminance in [0, 1] for a unit face normal and light vector.
   */
  function faceLuminance(normal, light = LIGHT_DIR, ambient = 0.1, diffuse = 0.9) {
    const dot = normal[0] * light[0] + normal[1] * light[1] + normal[2] * light[2];
    const lit = dot > 0 ? dot : 0;
    const lum = ambient + diffuse * lit;
    return lum <= 0 ? 0 : lum >= 1 ? 1 : lum;
  }

  /**
   * Render an array of pillars `{ x, y, height }` into an isometric character grid.
   * Returns an array of equal-width strings (`string[]`).
   */
  function renderIsoRelief(pillars, options = {}) {
    if (!Array.isArray(pillars) || pillars.length === 0) return [];

    const scaleX = options.scaleX !== undefined ? options.scaleX : 2;
    const scaleY = options.scaleY !== undefined ? options.scaleY : 1;
    const scaleZ = options.scaleZ !== undefined ? options.scaleZ : 1;
    const ramp = options.ramp !== undefined ? options.ramp : DEFAULT_BLOCK_RAMP;
    const background = options.background !== undefined ? options.background : " ";
    const light = options.light !== undefined ? options.light : LIGHT_DIR;

    const topChar = sampleBlockRamp(faceLuminance(NORMALS.top, light), ramp);
    const frontChar = sampleBlockRamp(faceLuminance(NORMALS.front, light), ramp);
    const sideChar = sampleBlockRamp(faceLuminance(NORMALS.side, light), ramp);

    // Compute exact screen-space bounding box from all pillars without altering heights.
    let uMin = Infinity;
    let uMax = -Infinity;
    let vMin = Infinity;
    let vMax = -Infinity;

    for (let i = 0; i < pillars.length; i++) {
      const { x, y, height } = pillars[i];
      if (height < 0) throw new Error("pillar height must be >= 0");
      const puMin = (x - (y + 1)) * scaleX;
      const puMax = (x + 1 - y) * scaleX;
      const pvMin = (x + y) * scaleY - height * scaleZ;
      const pvMax = (x + 1 + y + 1) * scaleY;
      if (puMin < uMin) uMin = puMin;
      if (puMax > uMax) uMax = puMax;
      if (pvMin < vMin) vMin = pvMin;
      if (pvMax > vMax) vMax = pvMax;
    }

    const colOrigin = Math.floor(uMin);
    const rowOrigin = Math.floor(vMin);
    const cols = Math.ceil(uMax) - colOrigin;
    const rows = Math.ceil(vMax) - rowOrigin;

    const chars = Array.from({ length: rows }, () => new Array(cols).fill(background));
    const zbuf = Array.from({ length: rows }, () => new Array(cols).fill(-Infinity));

    for (let i = 0; i < pillars.length; i++) {
      const { x, y, height } = pillars[i];
      const x0 = x;
      const x1 = x + 1;
      const y0 = y;
      const y1 = y + 1;

      const cStart = Math.max(0, Math.floor((x0 - y1) * scaleX) - colOrigin);
      const cEnd = Math.min(cols - 1, Math.ceil((x1 - y0) * scaleX) - colOrigin - 1);
      const rStart = Math.max(0, Math.floor((x0 + y0) * scaleY - height * scaleZ) - rowOrigin);
      const rEnd = Math.min(rows - 1, Math.ceil((x1 + y1) * scaleY) - rowOrigin - 1);

      for (let r = rStart; r <= rEnd; r++) {
        const v = rowOrigin + r + 0.5;
        for (let c = cStart; c <= cEnd; c++) {
          const u = colOrigin + c + 0.5;
          const a = u / scaleX; // X - Y

          // 1. Top face: Z = height, X in [x0, x1], Y in [y0, y1]
          const sTop = (v + height * scaleZ) / scaleY; // X + Y
          const tx = (sTop + a) / 2;
          const ty = (sTop - a) / 2;
          if (tx >= x0 && tx <= x1 && ty >= y0 && ty <= y1) {
            const depth = tx + ty + height;
            if (depth > zbuf[r][c]) {
              zbuf[r][c] = depth;
              chars[r][c] = topChar;
            }
          }

          if (height > 0) {
            // 2. Front-left face: Y = y1, X in [x0, x1], Z in [0, height]
            const fx = y1 + a;
            if (fx >= x0 && fx <= x1) {
              const fz = ((fx + y1) * scaleY - v) / scaleZ;
              if (fz >= 0 && fz <= height) {
                const depth = fx + y1 + fz;
                if (depth > zbuf[r][c]) {
                  zbuf[r][c] = depth;
                  chars[r][c] = frontChar;
                }
              }
            }

            // 3. Side-right face: X = x1, Y in [y0, y1], Z in [0, height]
            const sy = x1 - a;
            if (sy >= y0 && sy <= y1) {
              const sz = ((x1 + sy) * scaleY - v) / scaleZ;
              if (sz >= 0 && sz <= height) {
                const depth = x1 + sy + sz;
                if (depth > zbuf[r][c]) {
                  zbuf[r][c] = depth;
                  chars[r][c] = sideChar;
                }
              }
            }
          }
        }
      }
    }

    return chars.map(row => row.join(""));
  }

  return Object.freeze({
    LIGHT_DIR,
    NORMALS,
    faceLuminance,
    renderIsoRelief,
  });
});
