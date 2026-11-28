"use strict";

/**
 * Braille 2x4 subpixel plotting (Unicode U+2800..U+28FF block).
 *
 * For curves and point sets such as epsilon-delta pictures.
 * The caller supplies all points, bounds and segments; art never evaluates
 * functions or decides mathematical facts.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.MathRPGArt = root.MathRPGArt || {};
    root.MathRPGArt.braille = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const BRAILLE_BASE = 0x2800;

  // Unicode Braille Patterns dot-to-bit mapping for a 2x4 subpixel cell:
  //   col 0   col 1
  //   dot 1   dot 4   (row 0: 0x01, 0x08)
  //   dot 2   dot 5   (row 1: 0x02, 0x10)
  //   dot 3   dot 6   (row 2: 0x04, 0x20)
  //   dot 7   dot 8   (row 3: 0x40, 0x80)
  const DOT_BITS = Object.freeze([
    Object.freeze([0x01, 0x08]),
    Object.freeze([0x02, 0x10]),
    Object.freeze([0x04, 0x20]),
    Object.freeze([0x40, 0x80]),
  ]);

  function createGrid(cols, rows) {
    const grid = [];
    for (let r = 0; r < rows; r++) {
      grid.push(new Array(cols).fill(0));
    }
    return grid;
  }

  function setDot(grid, px, py) {
    const rows = grid.length;
    if (rows === 0) return;
    const cols = grid[0].length;
    const x = Math.round(px);
    const y = Math.round(py);
    if (x < 0 || x >= cols * 2 || y < 0 || y >= rows * 4) return;
    grid[y >> 2][x >> 1] |= DOT_BITS[y & 3][x & 1];
  }

  /**
   * Integer Bresenham line rasterizer in braille subpixel coordinates.
   */
  function drawLine(grid, x0, y0, x1, y1) {
    let x = Math.round(x0);
    let y = Math.round(y0);
    const tx = Math.round(x1);
    const ty = Math.round(y1);
    const dx = Math.abs(tx - x);
    const dy = Math.abs(ty - y);
    const sx = x < tx ? 1 : -1;
    const sy = y < ty ? 1 : -1;
    let err = dx - dy;

    while (true) {
      setDot(grid, x, y);
      if (x === tx && y === ty) break;
      const e2 = 2 * err;
      if (e2 > -dy) {
        err -= dy;
        x += sx;
      }
      if (e2 < dx) {
        err += dx;
        y += sy;
      }
    }
  }

  function toLines(grid) {
    return grid.map(row => {
      let line = "";
      for (let c = 0; c < row.length; c++) {
        line += String.fromCharCode(BRAILLE_BASE | row[c]);
      }
      return line;
    });
  }

  /**
   * Plot explicit subpixel coordinates `[[px, py], ...]` onto a `cols x rows` braille grid.
   */
  function plotDots(dots, cols, rows) {
    const grid = createGrid(cols, rows);
    for (let i = 0; i < dots.length; i++) {
      const pt = dots[i];
      const px = Array.isArray(pt) ? pt[0] : pt.x;
      const py = Array.isArray(pt) ? pt[1] : pt.y;
      setDot(grid, px, py);
    }
    return toLines(grid);
  }

  function mapPoint(x, y, options) {
    const pw = options.cols * 2;
    const ph = options.rows * 4;
    const xSpan = options.xMax - options.xMin;
    const ySpan = options.yMax - options.yMin;
    const px = xSpan === 0 ? 0 : Math.round(((x - options.xMin) / xSpan) * (pw - 1));
    const py = ySpan === 0 ? 0 : Math.round(((options.yMax - y) / ySpan) * (ph - 1));
    return [px, py];
  }

  /**
   * Plot caller-supplied data points (`[x, y]` or `{ x, y }`) within
   * `{ cols, rows, xMin, xMax, yMin, yMax, connect }`.
   * When `connect` is true, consecutive points are joined with Bresenham segments.
   */
  function plotPoints(points, options) {
    const { cols, rows, connect = false } = options;
    const grid = createGrid(cols, rows);
    let prev = null;

    for (let i = 0; i < points.length; i++) {
      const pt = points[i];
      const x = Array.isArray(pt) ? pt[0] : pt.x;
      const y = Array.isArray(pt) ? pt[1] : pt.y;
      const mapped = mapPoint(x, y, options);
      if (connect && prev !== null) {
        drawLine(grid, prev[0], prev[1], mapped[0], mapped[1]);
      } else {
        setDot(grid, mapped[0], mapped[1]);
      }
      prev = mapped;
    }
    return toLines(grid);
  }

  /**
   * Plot caller-supplied segments `[[x0, y0, x1, y1], ...]` in the same coordinate box.
   */
  function plotSegments(segments, options) {
    const { cols, rows } = options;
    const grid = createGrid(cols, rows);
    for (let i = 0; i < segments.length; i++) {
      const seg = segments[i];
      const [px0, py0] = mapPoint(seg[0], seg[1], options);
      const [px1, py1] = mapPoint(seg[2], seg[3], options);
      drawLine(grid, px0, py0, px1, py1);
    }
    return toLines(grid);
  }

  return Object.freeze({
    BRAILLE_BASE,
    DOT_BITS,
    createGrid,
    setDot,
    drawLine,
    toLines,
    plotDots,
    plotPoints,
    plotSegments,
  });
});
