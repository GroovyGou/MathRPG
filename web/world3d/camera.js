// World coordinates are independent of the view. The view maps positive camera Z into the clip volume.
export const STEP = 1 / 30;
export const position = n => [n.x, n.y, n.z];
const clamp = (n, low, high) => Math.min(high, Math.max(low, n));
const mix = (a, b, f) => a + (b - a) * f;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const ROAM_FOCAL = 0.8, ORBIT_FOCAL = 0.95 * 2.2;

export function bounds(nodes, ids) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const id of ids) position(nodes[id]).forEach((v, i) => {
    lo[i] = Math.min(lo[i], v);
    hi[i] = Math.max(hi[i], v);
  });
  if (!ids.length) return { center: [0, 0, 0], span: 1 };
  return { center: lo.map((v, i) => (v + hi[i]) / 2),
    span: Math.max(1, Math.hypot(...hi.map((v, i) => v - lo[i]))) };
}

export function projection(camera, width, height) {
  const { mode, yaw, pitch, zoom, center, span, eye } = camera;
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const roam = mode === "roam";
  const distance = roam ? 0 : 2.2 * span;
  const focal = Math.min(width, height) * (roam ? ROAM_FOCAL * (zoom ?? 1) : zoom * ORBIT_FOCAL);
  const near = span * 0.005, far = span * 1000;
  const axes = [[cy, 0, -sy], [-sy * sp, cp, -cy * sp], [sy * cp, sp, cy * cp]];
  // fit: the zoom that frames the whole realm, so apparent distances are measured from the fitted view.
  const fit = roam ? 1 : camera.fit ?? 1;
  return { axes, origin: roam ? eye : center, distance, focal, near, far, width, height, span, roam, fit };
}

export function project(point, view) {
  const d = position(point).map((v, i) => v - view.origin[i]);
  const z = dot(d, view.axes[2]) + view.distance;
  if (z <= view.near || z >= view.far) return null;
  return [view.width / 2 + dot(d, view.axes[0]) * view.focal / z,
    view.height / 2 - dot(d, view.axes[1]) * view.focal / z];
}

// The atlas looks straight down an orthographic camera. Clip a road against its four side planes.
export function atlasRoadInView(ax, ay, bx, by, left, top, right, bottom) {
  let first = 0, last = 1;
  const dx = bx - ax, dy = by - ay;
  for (let i = 0; i < 4; i++) {
    const direction = i === 0 ? dx : i === 1 ? -dx : i === 2 ? dy : -dy;
    const offset = i === 0 ? ax - left : i === 1 ? right - ax : i === 2 ? ay - top : bottom - ay;
    if (direction > 0) first = Math.max(first, -offset / direction);
    else if (direction < 0) last = Math.min(last, -offset / direction);
    else if (offset < 0) return false;
    if (first > last) return false;
  }
  return true;
}

export function atlasRoadDistance(ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay, length = dx * dx + dy * dy;
  const t = length ? clamp(-(ax * dx + ay * dy) / length, 0, 1) : 0;
  return (ax + dx * t) ** 2 + (ay + dy * t) ** 2;
}

export function fitZoom(camera, nodes, ids, width, height) {
  const view = projection({ ...camera, zoom: 1 }, width, height);
  let x = 1, y = 1;
  for (const id of ids) {
    const point = project(nodes[id], view);
    if (!point) continue;
    x = Math.max(x, Math.abs(point[0] - width / 2));
    y = Math.max(y, Math.abs(point[1] - height / 2));
  }
  return 0.8 * Math.min(width / 2 / x, height / 2 / y);
}

// Draw distance, in apparent distances: view depth times min(width, height) / (focal * span).
// One unit is about how far the realm's centre looks in a fitted orbit view. Zooming in brings
// everything closer in the same measure, so the fade recedes as if the camera moved forward.
export const DRAW_RANGES = Object.freeze({ near: 1.4, medium: 2.2, far: 3.6, unlimited: Infinity });
export const FOG_START = 0.55; // the fade begins at this fraction of the draw distance

export function drawRange(name) {
  return Object.hasOwn(DRAW_RANGES, name) ? DRAW_RANGES[name] : DRAW_RANGES.medium;
}

export function apparentScale(view) {
  return Math.min(view.width, view.height) * (view.fit ?? 1) / (view.focal * view.span);
}

// 0 in front of the fade, 1 at and beyond the draw distance (the shaders use the same smoothstep).
export function fogAmount(view, depth, range = view.drawDistance) {
  if (!(range < Infinity)) return 0;
  const start = FOG_START * range, d = depth * apparentScale(view);
  const t = clamp((d - start) / (range - start), 0, 1);
  return t * t * (3 - 2 * t);
}

// District names grow as the camera comes closer: 1 at an apparent distance of 1, within [low, high].
export function labelScale(view, depth, low = 0.45, high = 1) {
  const d = Math.max(1e-6, depth * apparentScale(view));
  return clamp(0.5 * d ** -0.75, low, high);
}

// Exponential approach rates per second. Higher is snappier.
const RATES = Object.freeze({ look: 16, zoom: 11, move: 7, glide: 8, spin: 4.5 });
const approach = (smooth, rate) => smooth ? 1 - Math.exp(-rate * STEP) : 1;

export class Simulation {
  constructor(style) {
    this.orbitAngles = [style.view?.yaw ?? 0.35, style.view?.pitch ?? 0.04];
    this.keys = new Set();
    this.taps = new Set();
    this.wheel = 0;
    this.tick = 0;
    this.remainder = 0;
    this.smooth = true; // false with reduced motion: every move lands at once
    this.speed = 1;     // the camera speed setting (a factor)
    this.drawRange = Infinity; // the draw distance; orbit zoom-out stops before the realm fades away
    this.camera = { mode: "orbit", yaw: this.orbitAngles[0], pitch: this.orbitAngles[1],
      zoom: 1, center: [0, 0, 0], eye: [0, 0, 0], span: 1 };
    this.sync();
  }

  // Targets follow the camera after a move that set it directly (flights, gateways, mode changes).
  sync() {
    const c = this.camera;
    this.goal = { yaw: c.yaw, pitch: c.pitch, zoom: c.zoom };
    this.velocity = [0, 0, 0];
    this.glide = [0, 0, 0];
    this.spin = [0, 0];
    this.previous = this.eased = c;
  }

  adopt() {
    if (this.camera !== this.eased) this.sync();
  }

  refit(world, nodes, ids, width, height) {
    this.camera = { ...this.camera, ...world };
    this.setMode(this.camera.mode, nodes, ids, width, height);
  }

  setMode(mode, nodes, ids, width, height) {
    const c = this.camera;
    if (c.mode === "orbit") this.orbitAngles = [c.yaw, c.pitch];
    if (c.mode !== mode && (mode === "roam" || mode === "orbit")) return this.switchMode(mode, nodes, ids, width, height);
    const distance = c.span * 1.1;
    const [x, y, z] = c.center;
    this.camera = { ...c, mode, zoom: 1,
      yaw: mode === "orbit" ? this.orbitAngles[0] : 0,
      pitch: mode === "orbit" ? this.orbitAngles[1] : -0.15,
      eye: [x, y + Math.sin(0.15) * distance, z - distance] };
    if (mode === "orbit") this.camera.zoom = this.camera.fit = fitZoom(this.camera, nodes, ids, width, height);
    this.wheel = 0;
    this.taps.clear();
    this.sync();
  }

  switchMode(mode, nodes, ids, width, height) {
    const c = this.camera;
    const forward = projection(c, 1, 1).axes[2];
    const distance = 2.2 * c.span;
    if (mode === "roam") {
      this.camera = { ...c, mode, zoom: c.zoom * ORBIT_FOCAL / ROAM_FOCAL,
        eye: c.center.map((v, i) => v - forward[i] * distance) };
    } else {
      const realm = c.center;
      this.camera = { ...c, mode, zoom: (c.zoom ?? 1) * ROAM_FOCAL / ORBIT_FOCAL,
        center: c.eye.map((v, i) => v + forward[i] * distance) };
      this.camera.fit = fitZoom({ ...this.camera, center: realm }, nodes, ids, width, height);
    }
    this.wheel = 0;
    this.taps.clear();
    this.sync();
  }

  look(yaw, pitch) {
    this.adopt();
    this.spin = [0, 0];
    this.goal.yaw = yaw;
    this.goal.pitch = clamp(pitch, -1.4, 1.4);
    if (!this.smooth) this.jump();
  }

  zoom(value) {
    this.adopt();
    // Zooming out never takes the realm's centre past most of the draw distance, so the world never vanishes.
    const fit = this.camera.mode === "orbit" ? this.camera.fit ?? 1 : 1;
    const low = this.camera.mode === "orbit" && Number.isFinite(this.drawRange) ? Math.max(0.3, fit / (0.8 * this.drawRange)) : 0.3;
    this.goal.zoom = clamp(value, Math.min(low, 12), 12);
    if (!this.smooth) this.jump();
  }

  // Keep turning after a drag is released, slowing down (orbit inertia). Rates in radians per second.
  fling(yawRate, pitchRate) {
    this.adopt();
    if (!this.smooth) return;
    const limit = 4;
    this.spin = [clamp(yawRate, -limit, limit), clamp(pitchRate, -limit, limit)];
  }

  halt() {
    this.adopt();
    this.spin = [0, 0];
  }

  jump() {
    this.previous = this.eased = this.camera = { ...this.camera, ...this.goal };
  }

  advance(elapsed) {
    this.remainder += elapsed;
    const count = Math.floor((this.remainder + 1e-9) / STEP);
    if (!count) return;
    this.remainder = Math.max(0, this.remainder - count * STEP);
    this.adopt();
    // After a long pause (a hidden tab), do not replay seconds of motion at once.
    const steps = Math.min(count, 8);
    for (let i = 0; i < steps; i++) {
      this.previous = this.camera;
      this.camera = this.step(this.camera, i === 0);
    }
    this.eased = this.camera;
    this.taps.clear();
    this.wheel = 0;
    this.tick += count;
  }

  step(c, first) {
    const { goal, smooth } = this;
    if (this.spin[0] || this.spin[1]) {
      goal.yaw += this.spin[0] * STEP;
      goal.pitch = clamp(goal.pitch + this.spin[1] * STEP, -1.4, 1.4);
      const decay = Math.exp(-RATES.spin * STEP);
      this.spin = this.spin.map(v => Math.abs(v * decay) < 0.02 ? 0 : v * decay);
    }
    const look = approach(smooth, RATES.look);
    const toward = (value, target, f) => Math.abs(target - value) < 1e-5 ? target : value + (target - value) * f;
    const yaw = toward(c.yaw, goal.yaw, look), pitch = toward(c.pitch, goal.pitch, look);
    const ratio = goal.zoom / c.zoom;
    const zoom = Math.abs(ratio - 1) < 1e-4 ? goal.zoom : c.zoom * ratio ** approach(smooth, RATES.zoom);
    let eye = c.eye;
    if (c.mode === "roam") {
      const held = key => Number(this.keys.has(key));
      const tapped = key => Number(this.taps.has(key) && !held(key));
      // The base speed is set in the toolbar; Shift is faster, Z much slower.
      const speed = c.span * (held("shift") ? 0.6 : 0.15) * (this.speed ?? 1) * (held("z") ? 0.2 : 1);
      const sy = Math.sin(yaw), cy = Math.cos(yaw);
      const world = (right, up, forward) => [sy * forward + cy * right, up, cy * forward - sy * right];
      const desired = world(held("d") - held("a"), held("e") - held("q"), held("w") - held("s")).map(v => v * speed);
      if (first) {
        // A tap shorter than one step still moves one step; the wheel moves a fixed distance. Both glide.
        const tap = world(tapped("d") - tapped("a"), tapped("e") - tapped("q"),
          tapped("w") - tapped("s")).map(v => v * speed * STEP);
        const wheel = world(0, 0, this.wheel);
        this.glide = this.glide.map((v, i) => v + tap[i] + wheel[i]);
      }
      const move = approach(smooth, RATES.move), still = c.span * 1e-4;
      this.velocity = this.velocity.map((v, i) => {
        const next = v + (desired[i] - v) * move;
        return !desired[i] && Math.abs(next) < still ? 0 : next;
      });
      const part = approach(smooth, RATES.glide);
      const glided = this.glide.map(v => Math.abs(v) < c.span * 1e-5 ? v : v * part);
      this.glide = this.glide.map((v, i) => v - glided[i]);
      if (this.velocity.some(Boolean) || glided.some(Boolean)) {
        eye = eye.map((v, i) => v + this.velocity[i] * STEP + glided[i]);
      }
    }
    if (yaw === c.yaw && pitch === c.pitch && zoom === c.zoom && eye === c.eye) return c;
    return { ...c, yaw, pitch, zoom, eye };
  }

  sample() {
    const alpha = this.remainder / STEP;
    const c = this.camera, p = this.previous;
    const time = Math.max(0, (this.tick - 1 + alpha) * STEP);
    // A camera set directly after the last step (a flight frame) is drawn as set.
    if (c !== this.eased || p === c) return { camera: c, time };
    return { camera: { ...c, eye: c.eye.map((v, i) => mix(p.eye[i], v, alpha)), yaw: mix(p.yaw, c.yaw, alpha),
      pitch: mix(p.pitch, c.pitch, alpha), zoom: mix(p.zoom, c.zoom, alpha) }, time };
  }
}

// Scale about the kept place so its view-space depth and frustum scale together.
// A change in canvas position (for example wrapped toolbar rows) is compensated in CSS pixels.
export function gatewayCamera(camera, from, to, span, viewport, point, viewportOffset = [0, 0]) {
  const ratio = span / camera.span;
  const fromPosition = position(from), toPosition = position(to);
  const translate = origin => origin.map((v, i) => toPosition[i] + (v - fromPosition[i]) * ratio);
  const next = { ...camera, span, center: translate(camera.center), eye: translate(camera.eye) };
  const view = projection(next, ...viewport);
  const projected = project(to, view);
  if (!projected) return next;
  const depth = dot(toPosition.map((v, i) => v - view.origin[i]), view.axes[2]) + view.distance;
  const x = (projected[0] - point[0] + viewportOffset[0]) * depth / view.focal;
  const y = (point[1] - projected[1] - viewportOffset[1]) * depth / view.focal;
  const shift = origin => origin.map((v, i) => v + x * view.axes[0][i] + y * view.axes[1][i]);
  return { ...next, center: shift(next.center), eye: shift(next.eye) };
}

// The atlas looks straight down from an altitude of 0.4 × min(width, height) CSS pixels, so a point's
// distance from the camera grows with its offset from the middle of the map (in CSS pixels).
export const ATLAS_FOG_SCALE = 1.6;

export function atlasFogAmount(dx, dy, width, height, range) {
  if (!(range < Infinity)) return 0;
  const altitude = 0.4 * Math.min(width, height), end = range * ATLAS_FOG_SCALE, start = FOG_START * end;
  const d = Math.sqrt(1 + (dx * dx + dy * dy) / (altitude * altitude));
  const t = clamp((d - start) / (end - start), 0, 1);
  return t * t * (3 - 2 * t);
}

// The atlas in 3D: the flat map (offsets u, v in CSS pixels from the middle of the view) lies on a ground plane
// tilted back by `pitch` and seen in perspective from `eye` CSS pixels away, so its far side runs towards a
// horizon above the view. Draw distance is measured from the eye, so the far side fades first.
export const ATLAS_PITCH = 1.0;
const ATLAS_TILT_FOG = 0.3; // fog distance unit, as a fraction of the eye distance

export function atlasTilt(width, height, pitch = ATLAS_PITCH) {
  const s = Math.sin(pitch), c = Math.cos(pitch), eye = 1.15 * Math.max(width, height, 1);
  // A flat offset to the screen offset and its perspective scale k (1 in the middle), or null behind the eye.
  const project = (u, v) => {
    const q = eye - v * s;
    if (q < eye * 0.05) return null;
    const k = eye / q;
    return [u * k, v * c * k, k];
  };
  // A screen offset back to the flat map, or null above the horizon.
  const unproject = (x, y) => {
    const den = c * eye + y * s;
    if (den <= c * eye * 0.02) return null;
    const v = y * eye / den;
    return [x * (eye - v * s) / eye, v];
  };
  // The flat box that holds every point of the view, for culling.
  const top = unproject(0, -height / 2), bottom = unproject(0, height / 2);
  const farV = top ? top[1] : -4 * height, nearV = bottom ? bottom[1] : height;
  const halfWidth = width / 2 * (eye - farV * s) / eye;
  const halfHeight = Math.max(Math.abs(farV), Math.abs(nearV));
  return { s, c, eye, project, unproject, width: 2 * halfWidth, height: 2 * halfHeight };
}

export function atlasTiltFog(u, v, tilt, range) {
  if (!(range < Infinity)) return 0;
  const q = tilt.eye - v * tilt.s;
  const d = 1 + Math.max(0, Math.hypot(u, v * tilt.c, q) - tilt.eye) / (ATLAS_TILT_FOG * tilt.eye);
  const end = range * ATLAS_FOG_SCALE, start = FOG_START * end;
  const x = clamp((d - start) / (end - start), 0, 1);
  return x * x * (3 - 2 * x);
}

