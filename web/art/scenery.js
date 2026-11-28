"use strict";

/**
 * Seeded ASCII scenery (sky dots, river bands, terrain texture) from a 64-bit seed.
 *
 * Uses our own BigInt implementation of SplitMix64 (public-domain algorithm,
 * Steele, Lea & Flood 2014). Never uses Math.random; identical output on every machine.
 * Scenery asserts no mathematical facts (atlas.md §4, law L4).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.scenery = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const MASK64 = 0xffffffffffffffffn;
  const GAMMA = 0x9e3779b97f4a7c15n;
  const MUL1 = 0xbf58476d1ce4e5b9n;
  const MUL2 = 0x94d049bb133111ebn;

  /**
   * 64-bit SplitMix64 PRNG using exact unsigned BigInt arithmetic.
   * Returns a stateful closure yielding unsigned 64-bit BigInts.
   */
  function splitmix64(seed) {
    let state = BigInt(seed) & MASK64;
    return function nextUint64() {
      state = (state + GAMMA) & MASK64;
      let z = state;
      z = ((z ^ (z >> 30n)) * MUL1) & MASK64;
      z = ((z ^ (z >> 27n)) * MUL2) & MASK64;
      return (z ^ (z >> 31n)) & MASK64;
    };
  }

  /**
   * Create a deterministic stream wrapper over SplitMix64.
   * `nextNibble()` unpacks 16 4-bit values (LSB first) per 64-bit output word.
   */
  function createRng(seed) {
    const nextUint64 = splitmix64(seed);
    let word = 0n;
    let nibblesLeft = 0;

    function nextNibble() {
      if (nibblesLeft === 0) {
        word = nextUint64();
        nibblesLeft = 16;
      }
      const value = Number(word & 0xfn);
      word >>= 4n;
      nibblesLeft--;
      return value;
    }

    function nextFloat() {
      return Number(nextUint64() >> 11n) / 9007199254740992;
    }

    function nextInt(bound) {
      if (bound <= 0) throw new Error("bound must be positive");
      return Number(nextUint64() % BigInt(bound));
    }

    return { nextUint64, nextNibble, nextFloat, nextInt };
  }

  function resolveRng(seedOrRng) {
    if (seedOrRng && typeof seedOrRng.nextNibble === "function") return seedOrRng;
    return createRng(seedOrRng !== undefined ? seedOrRng : 0n);
  }

  /**
   * Sparse night-sky rows with `.` and `+` dots.
   */
  function sky(width, height, seedOrRng) {
    const rng = resolveRng(seedOrRng);
    const lines = [];
    for (let r = 0; r < height; r++) {
      let line = "";
      for (let c = 0; c < width; c++) {
        const n = rng.nextNibble();
        line += n === 0 ? "+" : n <= 2 ? "." : " ";
      }
      lines.push(line);
    }
    return lines;
  }

  /**
   * River rows with clustered horizontal wave bands (`≈` and `~`).
   */
  function river(width, height, seedOrRng) {
    const rng = resolveRng(seedOrRng);
    const lines = [];
    for (let r = 0; r < height; r++) {
      let line = "";
      let inWave = false;
      for (let c = 0; c < width; c++) {
        const n = rng.nextNibble();
        if (inWave) {
          if (n < 11) {
            line += "≈";
          } else if (n === 11) {
            line += "~";
            inWave = false;
          } else {
            line += " ";
            inWave = false;
          }
        } else {
          if (n < 7) {
            line += "≈";
            inWave = true;
          } else {
            line += " ";
          }
        }
      }
      lines.push(line);
    }
    return lines;
  }

  /**
   * Ground / terrain texture rows using light shade, medium shade and speckles.
   */
  function terrain(width, height, seedOrRng) {
    const rng = resolveRng(seedOrRng);
    const lines = [];
    for (let r = 0; r < height; r++) {
      let line = "";
      for (let c = 0; c < width; c++) {
        const n = rng.nextNibble();
        line += n <= 9 ? "░" : n <= 12 ? "▒" : n <= 14 ? "·" : ",";
      }
      lines.push(line);
    }
    return lines;
  }

  /**
   * Combine sky, river and terrain strips deterministically from one 64-bit seed.
   */
  function sceneryStrip(width, options = {}) {
    const seed = options.seed !== undefined ? options.seed : 0n;
    const skyRows = options.skyRows !== undefined ? options.skyRows : 1;
    const riverRows = options.riverRows !== undefined ? options.riverRows : 1;
    const terrainRows = options.terrainRows !== undefined ? options.terrainRows : 1;
    const rng = createRng(seed);
    return [
      ...sky(width, skyRows, rng),
      ...river(width, riverRows, rng),
      ...terrain(width, terrainRows, rng),
    ];
  }

  return Object.freeze({
    splitmix64,
    createRng,
    sky,
    river,
    terrain,
    sceneryStrip,
  });
});
