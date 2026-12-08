export const SCENE_SECONDS = 7;
export const CUT_SECONDS = 0.9;
export const NEAR = 0.5;

export function timeline(t, count, length = SCENE_SECONDS, cut = CUT_SECONDS) {
  const total = Math.max(0, t) % (count * length);
  const index = Math.floor(total / length);
  const into = total - index * length;
  const local = into / length;
  const fade = into > length - cut ? (into - (length - cut)) / cut : 0;
  return { index, next: (index + 1) % count, local, cut: fade };
}

export function toCamera(p, cam) {
  const dx = p[0] - cam.pos[0], dy = p[1] - cam.pos[1], dz = p[2] - cam.pos[2];
  const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  const x = dx * cy - dz * sy;
  const z1 = dx * sy + dz * cy;
  return [x, dy * cp - z1 * sp, dy * sp + z1 * cp];
}

export function clipSegment(a, b, near = NEAR) {
  if (a[2] < near && b[2] < near) return null;
  if (a[2] >= near && b[2] >= near) return [a, b];
  const t = (near - a[2]) / (b[2] - a[2]);
  const cut = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near];
  return a[2] < near ? [cut, b] : [a, cut];
}

export function lookAt(pos, target) {
  const dx = target[0] - pos[0], dy = target[1] - pos[1], dz = target[2] - pos[2];
  return { pos, yaw: Math.atan2(dx, dz), pitch: Math.atan2(dy, Math.hypot(dx, dz)) };
}

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function ring(out, center, radius, steps, kind, turn = 0, axis = "y") {
  let last = null;
  for (let i = 0; i <= steps; i++) {
    const a = turn + (i / steps) * Math.PI * 2;
    const c = Math.cos(a) * radius, s = Math.sin(a) * radius;
    const p = axis === "y" ? [center[0] + c, center[1], center[2] + s] : [center[0] + c, center[1] + s, center[2]];
    if (last) out.push([last, p, kind]);
    last = p;
  }
}

function rotate(p, ax, ay) {
  const [x, y, z] = p;
  const y1 = y * Math.cos(ax) - z * Math.sin(ax), z1 = y * Math.sin(ax) + z * Math.cos(ax);
  return [x * Math.cos(ay) + z1 * Math.sin(ay), y1, -x * Math.sin(ay) + z1 * Math.cos(ay)];
}

function solid(points, edge) {
  const edges = [];
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) {
      const d = Math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1], points[i][2] - points[j][2]);
      if (Math.abs(d - edge) < 1e-6) edges.push([i, j]);
    }
  }
  return { points, edges };
}

const phi = (1 + Math.sqrt(5)) / 2;
const signs = [1, -1];
const icosahedron = solid(signs.flatMap(a => signs.flatMap(b => [[0, a, b * phi], [a, b * phi, 0], [b * phi, 0, a]])), 2);
const cube = solid(signs.flatMap(a => signs.flatMap(b => signs.map(c => [a, b, c]))), 2);
const octahedron = solid([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], Math.SQRT2);

function place(out, body, at, scale, ax, ay, kind) {
  const moved = body.points.map(p => {
    const r = rotate(p, ax, ay);
    return [at[0] + r[0] * scale, at[1] + r[1] * scale, at[2] + r[2] * scale];
  });
  for (const [i, j] of body.edges) out.push([moved[i], moved[j], kind]);
}

function terrainHeight(x, z) {
  return 3 * Math.sin(x * 0.15 + z * 0.1) + 2 * Math.cos(z * 0.13 - x * 0.05);
}

let terrainLines = null;

const terrain = {
  name: "grid",
  lines() {
    if (terrainLines) return terrainLines;
    const out = terrainLines = [];
    for (let x = -60; x <= 60; x += 5) {
      for (let z = -20; z < 160; z += 5) out.push([[x, terrainHeight(x, z), z], [x, terrainHeight(x, z + 5), z + 5], 0]);
    }
    for (let z = -20; z <= 160; z += 5) {
      for (let x = -60; x < 60; x += 5) out.push([[x, terrainHeight(x, z), z], [x + 5, terrainHeight(x + 5, z), z], z % 20 ? 0 : 1]);
    }
    return out;
  },
  camera(u) {
    const pos = [Math.sin(u * 2) * 8, 10 + Math.sin(u * 3) * 2, -15 + u * 55];
    return { pos, yaw: Math.sin(u * 2 + 0.6) * 0.25, pitch: -0.32 };
  },
};

const field = (() => {
  const random = rng(7);
  const nodes = [];
  for (let tries = 0; nodes.length < 24 && tries < 5000; tries++) {
    const p = [(random() - 0.5) * 80, 0, (random() - 0.5) * 80];
    if (nodes.every(q => Math.hypot(p[0] - q.p[0], p[2] - q.p[2]) > 11)) nodes.push({ p, r: 1.5 + random() * 3, h: 2 + random() * 9 });
  }
  const roads = [];
  nodes.forEach((n, i) => {
    const near = nodes.map((m, j) => [Math.hypot(n.p[0] - m.p[0], n.p[2] - m.p[2]), j]).sort((a, b) => a[0] - b[0]);
    for (const [, j] of near.slice(1, 4)) if (!roads.some(([a, b]) => (a === i && b === j) || (a === j && b === i))) roads.push([i, j]);
  });
  const length = ([i, j]) => Math.hypot(nodes[i].p[0] - nodes[j].p[0], nodes[i].p[2] - nodes[j].p[2]);
  const central = ([i, j]) => Math.hypot(nodes[i].p[0] + nodes[j].p[0], nodes[i].p[2] + nodes[j].p[2]);
  const route = [...roads].sort((x, y) => central(x) - central(y)).slice(0, 6).sort((x, y) => length(y) - length(x))[0];
  return { nodes, roads, route };
})();

const roadsScene = {
  name: "roads",
  lines(time) {
    const out = [];
    for (const n of field.nodes) {
      ring(out, n.p, n.r, 18, 0, time * 0.4);
      ring(out, [n.p[0], n.h, n.p[2]], n.r * 0.6, 12, 1, -time * 0.6);
      out.push([n.p, [n.p[0], n.h, n.p[2]], 1]);
    }
    for (const [a, b] of field.roads) out.push([field.nodes[a].p, field.nodes[b].p, 0]);
    return out;
  },
  camera(u) {
    const [a, b] = field.route;
    const from = field.nodes[a].p, to = field.nodes[b].p;
    const e = u * u * (3 - 2 * u);
    const along = (k, y) => [from[0] + (to[0] - from[0]) * k, y, from[2] + (to[2] - from[2]) * k];
    const pos = along(e - 0.35, 18 - e * 9);
    return lookAt([pos[0] - (to[2] - from[2]) * 0.2, pos[1], pos[2] + (to[0] - from[0]) * 0.2], along(Math.min(1.1, e + 0.4), 0));
  },
};

const tunnel = {
  name: "gateway",
  lines(time) {
    const out = [];
    for (let k = 0; k < 34; k++) ring(out, [0, 0, k * 6], 6, 20, k % 4 ? 0 : 1, k * 0.12 + time * 0.3, "z");
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2 + time * 0.1;
      out.push([[Math.cos(a) * 6, Math.sin(a) * 6, 0], [Math.cos(a) * 6, Math.sin(a) * 6, 33 * 6], 0]);
    }
    return out;
  },
  camera(u) {
    return { pos: [Math.sin(u * 5) * 1.2, Math.cos(u * 4) * 1.2, -10 + u * 150], yaw: Math.sin(u * 3) * 0.12, pitch: Math.cos(u * 2) * 0.06 };
  },
};

const solids = {
  name: "solids",
  lines(time) {
    const out = [];
    place(out, icosahedron, [0, 0, 0], 2.6, time * 0.35, time * 0.5, 0);
    place(out, cube, [-10, 1, 3], 2.2, time * 0.6, -time * 0.4, 1);
    place(out, octahedron, [10, -1, -2], 3.6, -time * 0.5, time * 0.3, 0);
    for (let x = -24; x <= 24; x += 4) out.push([[x, -6, -24], [x, -6, 24], 0]);
    for (let z = -24; z <= 24; z += 4) out.push([[-24, -6, z], [24, -6, z], 0]);
    return out;
  },
  camera(u) {
    const a = -0.6 + u * 1.6, d = 26 - u * 6;
    return lookAt([Math.sin(a) * d, 5 + u * 4, Math.cos(a) * d], [0, 0, 0]);
  },
};

const torus = {
  name: "torus",
  lines(time) {
    const out = [];
    const big = 7, small = 2.4, around = 24, across = 12;
    const at = (i, j) => {
      const a = (i / around) * Math.PI * 2, b = (j / across) * Math.PI * 2;
      return rotate([(big + small * Math.cos(b)) * Math.cos(a), small * Math.sin(b), (big + small * Math.cos(b)) * Math.sin(a)],
        0.9 + time * 0.2, time * 0.35);
    };
    for (let i = 0; i < around; i++) {
      for (let j = 0; j < across; j++) {
        out.push([at(i, j), at(i + 1, j), j % 3 ? 0 : 1]);
        out.push([at(i, j), at(i, j + 1), 0]);
      }
    }
    return out;
  },
  camera(u) {
    const a = 0.4 + u * 0.9, d = 34 - u * 16;
    return lookAt([Math.sin(a) * d, 6 - u * 4, Math.cos(a) * d], [0, 0, 0]);
  },
};

export const scenes = [terrain, roadsScene, tunnel, solids, torus];

function whip(cam, cut) {
  if (!cut) return cam;
  const push = cut * cut * 40;
  const f = [Math.sin(cam.yaw) * Math.cos(cam.pitch), Math.sin(cam.pitch), Math.cos(cam.yaw) * Math.cos(cam.pitch)];
  return { pos: [cam.pos[0] + f[0] * push, cam.pos[1] + f[1] * push, cam.pos[2] + f[2] * push], yaw: cam.yaw + cut * 0.35,
    pitch: cam.pitch };
}

export function frameLines(time, width, height, list = scenes) {
  const { index, next, local, cut } = timeline(time, list.length);
  const passes = [[list[index], whip(list[index].camera(local), cut), 1 - cut]];
  if (cut) passes.push([list[next], list[next].camera(0), cut]);
  const focal = Math.min(width, height) * 0.9;
  const drawn = [];
  for (const [scene, cam, alpha] of passes) {
    for (const [a, b, kind] of scene.lines(time)) {
      const seg = clipSegment(toCamera(a, cam), toCamera(b, cam));
      if (!seg) continue;
      const [p, q] = seg;
      drawn.push([width / 2 + (p[0] * focal) / p[2], height / 2 - (p[1] * focal) / p[2],
        width / 2 + (q[0] * focal) / q[2], height / 2 - (q[1] * focal) / q[2], kind, alpha]);
    }
  }
  return drawn;
}

export function startBackdrop(canvas, { playing = true, signal, colors = ["#39e6ff", "#ff4fd8"], frame = f => requestAnimationFrame(f),
  stopFrame = id => globalThis.cancelAnimationFrame?.(id), onChange = () => {}, ratio = () => Math.min(globalThis.devicePixelRatio || 1, 1.5) } = {}) {
  const ctx = canvas.getContext("2d");
  let time = 0, last = null, handle = null, on = false;
  const paint = () => {
    const r = ratio();
    const w = Math.max(1, Math.round(canvas.clientWidth * r)), h = Math.max(1, Math.round(canvas.clientHeight * r));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    ctx.clearRect(0, 0, w, h);
    ctx.lineWidth = Math.max(1, r);
    const groups = new Map();
    for (const line of frameLines(time, w, h)) {
      const key = `${line[4]}|${line[5].toFixed(2)}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(line);
    }
    for (const [key, lines] of groups) {
      const [kind, alpha] = key.split("|");
      ctx.strokeStyle = colors[Number(kind)] ?? colors[0];
      ctx.globalAlpha = Number(alpha) * (kind === "1" ? 0.55 : 0.4);
      ctx.beginPath();
      for (const [x1, y1, x2, y2] of lines) {
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  };
  const tick = now => {
    handle = null;
    if (!on) return;
    if (last !== null) time += Math.min(0.1, Math.max(0, (now - last) / 1000));
    last = now;
    paint();
    handle = frame(tick);
  };
  const controller = {
    play() {
      if (on) return;
      on = true;
      last = null;
      handle = frame(tick);
      onChange(true);
    },
    pause() {
      if (!on) return;
      on = false;
      if (handle !== null) stopFrame(handle);
      handle = null;
      paint();
      onChange(false);
    },
    toggle() {
      if (on) controller.pause();
      else controller.play();
    },
    playing: () => on,
    time: () => time,
  };
  paint();
  if (playing) controller.play();
  else onChange(false);
  signal?.addEventListener("abort", () => {
    on = false;
    if (handle !== null) stopFrame(handle);
    handle = null;
  }, { once: true });
  return controller;
}
