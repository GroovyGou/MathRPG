import { atlasRoadDistance, atlasRoadInView, Simulation, gatewayCamera, position, project, projection,
  apparentScale, drawRange, fogAmount, labelScale, atlasFogAmount, atlasTilt, atlasTiltFog, ATLAS_FOG_SCALE, FOG_START }
  from "./camera.js";
import { atlasRegionsOf, atlasRoadsOf, drawDistanceOf, saveSetting, worldDetailOf, ATLAS_ROADS, DRAW_DISTANCES }
  from "../play/settings.js";
import { canUnpack, districtPalette, fullQuestion, fullSession, fullURL, fullWorldFor, streamFull, WHOLE_PROOF_NOTE } from "./full.js";
import { atlasImpostors, markStatement, SceneCache, World, appearanceKind, conditionalText, isConditional, kindOf, loadScene, phase, roadDirection,
  LAYOUT_NAMES, LayoutTransition, layoutFor, areaName, colourFor, colourURL, referenceScenes } from "./scene.js";
import * as shader from "./shaders.js";
import { buildIndex, createSearch, wireSearch } from "./search.js";
import { buildRaid, loadRaid, showRaid } from "./raid.js";
import { checkTextVectors, hoverText, showPlaceTexts } from "./texts.js";
import { anatomyLines, anatomyNote, anatomyView, loadWorldAnatomy, mapAnatomy } from "./anatomy.js";
import { attachAudit } from "./statement-audit.js";
import { AtlasFrame, ATLAS_BUDGET, ATLAS_POINT_BUDGET, atlasLOD, compassColours, atlasLayout, atlasRoadButton, atlasRoadDescription, atlasURL, gatewayRoute, gatewayScene, loadAtlas, loadLegacyAtlas, sceneWorld, searchWorlds } from "./atlas.js";

const placeAddress = node => node.address ?? node.name;
const UNKNOWN_PLACE = "no place with this name in this world";

function addressURL(href, name) {
  const url = new URL(href);
  url.searchParams.delete("place");
  url.hash = name === null ? "" : `p=${encodeURIComponent(name)}`;
  return url;
}

export function createPlaceNavigation(world, history, getHref, show) {
  const ids = new Map(world.visibleIds.map(id => [placeAddress(world.nodes[id]), id]));
  let route = [], applied;
  const key = () => JSON.stringify([getHref(), history.state?.worldPlace]);

  function apply(name, savedRoute) {
    const id = ids.get(name) ?? -1;
    world.back(0);
    route = [];
    if (id >= 0) {
      for (const step of savedRoute ?? [name]) {
        const next = ids.get(step);
        if (next === undefined || !world.visible(next) || !world.enter(next)) break;
        route.push(step);
      }
      if (savedRoute && route.length !== savedRoute.length) return apply(name);
    }
    show(id, name !== null && id < 0 ? UNKNOWN_PLACE : "");
  }

  function commit(name) {
    const url = addressURL(getHref(), name);
    const state = { ...history.state, worldPlace: { name, route: route.slice() } };
    if (JSON.stringify([url.href, state.worldPlace]) !== key()) history.pushState(state, "", url);
    applied = key();
  }

  return {
    restore() {
      const current = key();
      if (current === applied) return;
      applied = current;
      const url = new URL(getHref());
      const name = new URLSearchParams(url.hash.slice(1)).get("p") ?? url.searchParams.get("place");
      const saved = history.state?.worldPlace;
      apply(name, saved?.name === name ? saved.route : undefined);
    },
    open(name) {
      apply(name);
      commit(name);
    },
    enter(id) {
      if (!world.enter(id)) return false;
      const name = placeAddress(world.nodes[id]);
      route.push(name);
      show(id, "");
      commit(name);
      return true;
    },
    back(level = route.length - 1) {
      if (!world.back(level)) return false;
      route.length = level;
      const name = route.at(-1) ?? null;
      show(ids.get(name) ?? -1, "");
      commit(name);
      return true;
    },
  };
}

const DEFAULT_EDGE = [null, 0.7, null];
const ROAD_COLOURS = { stone: [0.69, 0.66, 0.56, 0.6], glow: [1, 0.925, 0.745, 0.9],
  gold: [1, 0.77, 0.376, 0.9] };
const SCAFFOLD = "#8D8676";
const DIM_STONE = "#746F64";
const CRITICAL_ROAD = 6;
// River blue and amber from the grammar's colour families. Paper / night contrast:
// down 5.97:1 / 5.94:1, up 4.11:1 / 10.05:1.
const FOCUS_ROADS = {
  down: ["#365C94", "#6F8FE8", 2, [7, 5]],
  up: ["#A26817", "#E8B85C", 2, null],
  chain: ["#916116", "#E8B85C", 3.5, [8, 3]],
};
const PLACE_STRIDE = 10;
const ROAD_STRIDE = 15;
const LAYOUT_TEXTURE_WIDTH = 256;
const COMPASS_VERTICES = 128;
const NODE_COLOURS = { top: "#FF7333", chain: "#E8B85C", definition: "#8FB3FF", result: "#BFAD85",
  axiom: "#8D8676", bedrock: "#8D8676" };
const KIND_LIGHTNESS = { Axiom: 0.30, Bedrock: 0.40, Definition: 0.85, Lemma: 0.65,
  Proposition: 0.65, Theorem: 0.50 };

function rgba(value) {
  const hex = /^#([\da-f]{6})$/i.exec(value);
  if (hex) return [...hex[1].match(/../g).map(v => parseInt(v, 16) / 255), 1];
  const rgb = /^rgba?\(([^)]+)\)$/.exec(value);
  if (rgb) {
    const [r, g, b, a = 1] = rgb[1].split(",").map(Number);
    return [r / 255, g / 255, b / 255, a];
  }
  return [0.75, 0.68, 0.52, 1];
}

function placeColour(value, kind) {
  const colour = rgba(value), rgb = colour.slice(0, 3);
  const high = Math.max(...rgb), low = Math.min(...rgb), light = (high + low) / 2;
  const goal = KIND_LIGHTNESS[kind] ?? light;
  // The scene supplies the hue. Adjust lightness without rotating that hue.
  const channels = rgb.map(c => goal < light ? c * goal / light :
    (light < 1 ? c + (1 - c) * (goal - light) / (1 - light) : c));
  return [...channels, kind === "Conjecture" ? colour[3] * 0.4 : colour[3]];
}

function foundationSizeColour(t, dark) {
  const [start, end] = dark ? [[0.32, 0.55, 0.69], [0.77, 0.94, 1]] :
    [[0.40, 0.54, 0.64], [0.08, 0.25, 0.39]];
  return start.map((value, i) => value + t * (end[i] - value));
}

function foundationAreaColour(angle, dark) {
  if (angle === undefined) return dark ? [0.68, 0.68, 0.68] : [0.39, 0.39, 0.39];
  const hue = angle * 6 / (2 * Math.PI);
  const light = dark ? 0.70 : 0.34, chroma = (1 - Math.abs(2 * light - 1)) * 0.57;
  return [0, 4, 2].map(offset => light + chroma * (Math.max(0, Math.min(1,
    Math.abs((hue + offset) % 6 - 3) - 1)) - 0.5));
}

const cssColour = rgb => `rgb(${rgb.map(value => Math.round(value * 255)).join(",")})`;

function foundationLegend(composition, mode, dark) {
  if (mode === "size") return composition.sizeLabels().map(size => [
    "foundation-size", cssColour(foundationSizeColour(composition.sizeFraction(size), dark)), String(size),
  ]);
  return composition.present.map(id => {
    const [name, angle] = composition.areas[id];
    return ["foundation-area", cssColour(foundationAreaColour(angle, dark)), areaName(name)];
  });
}

function foundationPanel(composition, node) {
  const profile = composition?.profile(node);
  if (!profile) return "";
  const style = area => {
    const angle = composition.areas[area]?.[1];
    return `--area-light:${cssColour(foundationAreaColour(angle, false))};--area-dark:${cssColour(foundationAreaColour(angle, true))}`;
  };
  const bar = profile.shares.map(({ area, count }) =>
    `<span style="flex-grow:${count};${style(area)}"></span>`).join("");
  const legend = profile.shares.map(({ area, name, percent }) =>
    `<li><i class="dot" aria-hidden="true" style="${style(area)}"></i>${esc(name)} ${percent}</li>`).join("");
  const corners = profile.corners.map(({ name, count, percent }) =>
    `<li>${percent} of its foundations are also foundations of ${esc(name)}` +
    `<meter aria-hidden="true" min="0" max="${profile.size}" value="${count}"></meter></li>`).join("");
  return '<section class="foundation-profile"><h3>Foundation composition</h3>' +
    `<div class="foundation-bar" aria-hidden="true">${bar}</div><ul>${legend}</ul>` +
    (corners ? `<h3>Corner profile</h3><ul class="corner-profile">${corners}</ul>` : "") + "</section>";
}

function program(gl, vertex, fragment, allocate = () => gl.createProgram()) {
  const result = allocate("Program");
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      const error = gl.getShaderInfoLog(s);
      gl.deleteShader(s);
      throw new Error(error);
    }
    gl.attachShader(result, s);
    gl.deleteShader(s);
  }
  gl.linkProgram(result);
  if (!gl.getProgramParameter(result, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(result));
  const uniforms = {};
  for (let i = 0; i < gl.getProgramParameter(result, gl.ACTIVE_UNIFORMS); i++) {
    const { name } = gl.getActiveUniform(result, i);
    uniforms[name] = gl.getUniformLocation(result, name);
  }
  return { result, uniforms };
}

// Two RGBA texels per place hold the start and end offsets. Roads and proof marks
// address the same texels as places, so a change costs one upload for the entire scene.
function layoutVertex(source, kind = "place") {
  const transition = `
uniform highp sampler2D uLayout;
uniform bool uClassic;
uniform float uLayoutProgress;
vec3 offsetPlace(vec3 point, float id) {
  if (uClassic) return point;
  int index = 2 * int(id);
  ivec2 cell = ivec2(index % ${LAYOUT_TEXTURE_WIDTH}, index / ${LAYOUT_TEXTURE_WIDTH});
  vec3 from = texelFetch(uLayout, cell, 0).xyz;
  vec3 to = texelFetch(uLayout, cell + ivec2(1, 0), 0).xyz;
  return point + mix(from, to, uLayoutProgress);
}
`;
  const ids = kind === "road" ? "layout(location=5) in vec2 aLayoutIDs;" :
    kind === "proof" ? "layout(location=5) in float aLayoutID;" : "";
  if (kind === "road") {
    source = source.replace("vec3 a = cameraPoint(aUsed), b = cameraPoint(aUser);", `
  vec3 used = offsetPlace(aUsed, aLayoutIDs.x), user = offsetPlace(aUser, aLayoutIDs.y);
  vec3 a = cameraPoint(used), b = cameraPoint(user);
`).replace("if (uFlow) {", `if (uFlow) {
    float roadLength = uClassic ? aRoad.x : max(distance(used, user), uSpeedStreak.x * 0.2);`)
      .replace("uSpeedStreak.y / aRoad.x", "uSpeedStreak.y / roadLength")
      .replace("uSpeedStreak.x, aRoad.xy", "uSpeedStreak.x, vec2(roadLength, aRoad.y)");
  } else {
    const id = kind === "proof" ? "aLayoutID" : "aPlaceStyle.y - 1.0";
    source = source.replace("cameraPoint(aPlace)", `cameraPoint(offsetPlace(aPlace, ${id}))`);
  }
  return source.replace("void main()", transition + ids + "\nvoid main()");
}

const compassVertex = shader.pickVertex.split("layout(location=1)")[0] + `
uniform vec3 uRing; // centre x/z and radius
void main() {
  float angle = float(gl_VertexID) * (6.28318530718 / ${COMPASS_VERTICES}.0);
  vec2 point = uRing.xy + uRing.z * vec2(cos(angle), sin(angle));
  gl_Position = clipPoint(cameraPoint(vec3(point.x, 0.0, point.y)));
}`;

// The whole-proof layer (full.js): one point per place, one draw call. Positions are the classic ground only, so the
// layer is drawn in the classic layout; colour is the district palette mixed into the background, so it stays dim.
const FULL_PALETTE = 16;
const fullPrelude = shader.pickVertex.split("layout(location=1)")[0];
const fullVertex = fullPrelude + `
layout(location=0) in vec3 aPoint;
layout(location=1) in float aDistrict;
uniform vec3 uPalette[${FULL_PALETTE}];
uniform vec3 uBackground;
uniform float uSpan;
uniform float uFocal;
uniform bool uRoam;
uniform float uPixelRatio;
uniform int uSelected;
flat out vec4 vColour;
void main() {
  vec3 p = cameraPoint(aPoint);
  float fade = fogAmount(p.z);
  if (fade >= 0.999 || p.z <= uDepth.x) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  gl_Position = clipPoint(p);
  float k = uRoam ? uSpan / (4.0 * p.z) : uFocal * uSpan / (min(uSize.x, uSize.y) * p.z);
  vec3 colour = uPalette[min(int(aDistrict + 0.5), ${FULL_PALETTE - 1})];
  if (gl_VertexID == uSelected) {
    gl_PointSize = 11.0 * uPixelRatio;
    vColour = vec4(colour, 1.0);
  } else {
    gl_PointSize = 2.0 * clamp(k, 0.75, 1.6) * uPixelRatio;
    vColour = vec4(mix(uBackground, colour, 0.55), 0.8 * (1.0 - fade));
  }
}
`;
const fullFragment = `#version 300 es
precision highp float;
flat in vec4 vColour;
out vec4 colour;
void main() {
  vec2 d = gl_PointCoord - 0.5;
  if (dot(d, d) > 0.25) discard;
  colour = vColour;
}
`;
const fullPickVertex = fullPrelude + `
layout(location=0) in vec3 aPoint;
uniform float uPickDiameter;
uniform int uBase;
flat out uint vId;
void main() {
  vec3 p = cameraPoint(aPoint);
  if (fogAmount(p.z) >= 0.999 || p.z <= uDepth.x) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  gl_Position = clipPoint(p);
  gl_PointSize = uPickDiameter;
  vId = uint(uBase + gl_VertexID + 1);
}
`;

function projectLayout(node, view, layout, index, point) {
  const x = node.x + layout.offset(3 * index) - view.origin[0];
  const y = node.y + layout.offset(3 * index + 1) - view.origin[1];
  const z = node.z + layout.offset(3 * index + 2) - view.origin[2];
  const [right, up, forward] = view.axes;
  const depth = x * forward[0] + y * forward[1] + z * forward[2] + view.distance;
  if (depth <= view.near || depth >= view.far) return false;
  point[0] = view.width / 2 + (x * right[0] + y * right[1] + z * right[2]) * view.focal / depth;
  point[1] = view.height / 2 - (x * up[0] + y * up[1] + z * up[2]) * view.focal / depth;
  point[2] = depth;
  return true;
}

function districtLabelOrder(a, b) {
  const size = (b.districtSize || 0) - (a.districtSize || 0);
  return size || (a.district < b.district ? -1 : a.district > b.district ? 1 : 0);
}

function positionLabel(entry, view, layout) {
  const { label, point, index } = entry;
  entry.visible = projectLayout(label, view, layout, index, point) &&
    point[0] >= 0 && point[0] <= view.width && point[1] >= 0 && point[1] <= view.height;
  if (!entry.visible) return;
  // Names fade with the scene and are not shown past the draw distance.
  entry.fade = label.compass ? 0 : fogAmount(view, point[2]);
  if (entry.fade >= 0.98) {
    entry.visible = false;
    return;
  }
  // Measured live labels: district names grow as the camera comes closer.
  const scaled = entry.baseWidth > 0 && label.districtSize;
  if (entry.baseWidth > 0) {
    entry.scale = scaled ? labelScale(view, point[2]) : 1;
    entry.width = entry.baseWidth * entry.scale;
    entry.height = entry.baseHeight * entry.scale;
  }
  const { width } = entry;
  const x = point[0] + (label.top ? 14 : -width / 2);
  entry.left = label.compass ? x : Math.max(4, Math.min(view.width - width - 4, x));
  entry.top = point[1] - (label.compass ? 6 : scaled ? entry.height * 0.75 : 14);
}

function resolveDistrictLabels(entries) {
  // Districts arrive in priority order. Only accepted boxes can hide a later label.
  const gap = 4; // CSS pixels, including room for the text shadow
  for (let i = 0; i < entries.length; i++) {
    const entry = entries[i];
    if (!entry.label.districtSize) break;
    if (!entry.visible) continue;
    for (let j = 0; j < i; j++) {
      const kept = entries[j];
      if (kept.visible && entry.left < kept.left + kept.width + gap && kept.left < entry.left + entry.width + gap &&
          entry.top < kept.top + kept.height + gap && kept.top < entry.top + entry.height + gap) {
        entry.visible = false;
        break;
      }
    }
  }
}

function attribute(gl, index, size, stride, offset, divisor = 1) {
  gl.enableVertexAttribArray(index);
  gl.vertexAttribPointer(index, size, gl.FLOAT, false, stride * 4, offset * 4);
  gl.vertexAttribDivisor(index, divisor);
}

function cameraUniforms(gl, view, p, width, height) {
  gl.useProgram(p.result);
  const u = p.uniforms;
  const a = view.axes;
  gl.uniformMatrix3fv(u.uAxes, false,
    [a[0][0], a[1][0], a[2][0], a[0][1], a[1][1], a[2][1], a[0][2], a[1][2], a[2][2]]);
  gl.uniform3fv(u.uOrigin, view.origin);
  gl.uniform2f(u.uScale, 2 * view.focal / view.width, 2 * view.focal / view.height);
  if (u.uSize) gl.uniform2f(u.uSize, width, height);
  gl.uniform2f(u.uDepth, view.near, view.far);
  gl.uniform1f(u.uDistance, view.distance);
  if (u.uFog) {
    const range = view.drawDistance;
    if (range < Infinity) gl.uniform3f(u.uFog, apparentScale(view), FOG_START * range, range);
    else gl.uniform3f(u.uFog, 0, 0, 0);
  }
  return u;
}

function box(vertical, x = 0.76, z = 0.76, offset = [0, 0, 0]) {
  const points = [[-x, -vertical, -z], [x, -vertical, -z], [x, vertical, -z], [-x, vertical, -z],
    [-x, -vertical, z], [x, -vertical, z], [x, vertical, z], [-x, vertical, z]]
    .map(point => point.map((v, i) => v + offset[i]));
  return [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [3, 2, 6, 7], [1, 2, 6, 5], [0, 3, 7, 4]]
    .flatMap(([i, j, k, l]) => [points[i], points[j], points[k], points[i], points[k], points[l]]).flat();
}

function scaffold() {
  const beams = [];
  for (let axis = 0; axis < 3; axis++) {
    const half = [0.10, 0.10, 0.10];
    half[axis] = 0.82;
    for (const a of [-0.72, 0.72]) for (const b of [-0.72, 0.72]) {
      const offset = [0, 0, 0];
      offset[(axis + 1) % 3] = a;
      offset[(axis + 2) % 3] = b;
      beams.push(...box(half[1], half[0], half[2], offset));
    }
  }
  return beams;
}

function octahedron() {
  const rim = [[1, 0, 0], [0, 0, 1], [-1, 0, 0], [0, 0, -1]];
  return rim.flatMap((a, i) => [[a, rim[(i + 1) % 4], [0, 1, 0]],
    [a, rim[(i + 1) % 4], [0, -1, 0]]]).flat(2);
}

function hexagonalPrism() {
  const rim = height => Array.from({ length: 6 }, (_, i) =>
    [0.88 * Math.cos(i * Math.PI / 3), height, 0.88 * Math.sin(i * Math.PI / 3)]);
  const bottom = rim(-0.76), top = rim(0.76), triangles = [];
  for (let i = 0; i < 6; i++) {
    const j = (i + 1) % 6;
    triangles.push(bottom[i], bottom[j], top[j], bottom[i], top[j], top[i]);
    if (i > 0 && i < 5) triangles.push(bottom[0], bottom[i], bottom[j], top[0], top[j], top[i]);
  }
  return triangles.flat();
}

function ring(inner = 0.55) {
  const point = (i, r) => [Math.cos(i * Math.PI / 8) * r, Math.sin(i * Math.PI / 8) * r, 0];
  return Array.from({ length: 16 }, (_, i) => [point(i, 1), point(i + 1, 1), point(i, inner),
    point(i, inner), point(i + 1, 1), point(i + 1, inner)]).flat(2);
}

const shapeOf = { Definition: "cube", Axiom: "slab", Bedrock: "slab", Theorem: "octahedron", Conjecture: "ring" };

const placeShape = node => ["structure", "class"].includes(node.kind) ? "prism" :
  shapeOf[appearanceKind(node)] || "sphere";

const PROFILE_MS = 5000;
const MAX_PIXEL_RATIO = 1.5;
const PASS_NAMES = ["roads", "meshes", "spheres", "flow", "gateways", "picking"];

class FrameProfile {
  constructor(gl, output, summary) {
    this.gl = gl;
    this.output = output;
    this.summary = summary;
    this.timer = gl.getExtension("EXT_disjoint_timer_query_webgl2");
    this.pending = [];
    this.passes = Object.fromEntries(PASS_NAMES.map(name => [name,
      { runs: 0, calls: 0, instances: 0, gpuMs: 0, samples: 0 }]));
    this.cpu = { js: 0, scene: 0, overlay: 0, picking: 0, upload: 0, draw: 0 };
    this.domWrites = 0;
    this.uploads = 0;
    this.frames = 0;
    this.start = null;
    this.done = false;
    this.disjoint = false;
  }

  beginPass(name) {
    this.pass = this.passes[name] ??= { runs: 0, calls: 0, instances: 0, gpuMs: 0, samples: 0 };
    this.pass.runs++;
    if (!this.timer || this.disjoint || this.pending.length >= 120) return;
    this.query = this.gl.createQuery();
    if (this.query) this.gl.beginQuery(this.timer.TIME_ELAPSED_EXT, this.query);
  }

  endPass() {
    if (this.query) {
      this.gl.endQuery(this.timer.TIME_ELAPSED_EXT);
      this.pending.push({ query: this.query, pass: this.pass });
      this.query = null;
    }
    this.pass = null;
  }

  poll(now) {
    if (this.start === null || this.done) return;
    const gl = this.gl;
    if (this.timer) this.disjoint ||= Boolean(gl.getParameter(this.timer.GPU_DISJOINT_EXT));
    while (this.pending.length) {
      const { query, pass } = this.pending[0];
      if (!this.disjoint && !gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) break;
      if (!this.disjoint) {
        pass.gpuMs += gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6;
        pass.samples++;
      }
      gl.deleteQuery(query);
      this.pending.shift();
    }
    if (!this.end || (this.pending.length && now - this.end < 2000)) return;
    for (const { query } of this.pending) gl.deleteQuery(query);
    this.pending.length = 0;
    const cpuMs = Object.fromEntries(Object.entries(this.cpu).map(([name, ms]) => [name, ms / this.frames]));
    const passes = Object.fromEntries(Object.entries(this.passes).map(([name, p]) => [name, {
      callsPerFrame: p.calls / this.frames, instancesPerFrame: p.instances / this.frames,
      runsPerFrame: p.runs / this.frames,
      gpuMsPerPass: p.samples && !this.disjoint ? p.gpuMs / p.samples : null,
      gpuSamples: this.disjoint ? 0 : p.samples,
    }]));
    const gpu = !this.timer ? "GPU timing unavailable (EXT_disjoint_timer_query_webgl2)" :
      this.disjoint ? "GPU timing invalidated by a disjoint event" : "GPU time per pass";
    const fixed = n => n.toFixed(2);
    const domWrites = this.domWrites / this.frames;
    const uploads = this.uploads / this.frames;
    const stages = Object.entries(cpuMs).map(([name, ms]) => `${name} ${fixed(ms)}`).join(", ");
    const activePasses = Object.values(passes).filter(pass => pass.runsPerFrame);
    const gpuMsPerFrame = activePasses.length && activePasses.every(pass => pass.gpuMsPerPass !== null) ?
      activePasses.reduce((sum, pass) => sum + pass.gpuMsPerPass * pass.runsPerFrame, 0) : null;
    const gpuSummary = gpuMsPerFrame !== null ? `GPU ${fixed(gpuMsPerFrame)} ms/frame (timed passes)` :
      !this.timer || this.disjoint ? gpu : "GPU timing samples incomplete";
    this.summary.textContent = `CPU ms/frame ${stages} · ${fixed(domWrites)} DOM writes/frame · ` +
      `${fixed(uploads)} buffer uploads/frame · ${gpuSummary}`;
    this.output.textContent = [
      `Profile: ${this.frames} frames / ${fixed((this.end - this.start) / 1000)} s`,
      gpu + " · calls/frame · instances/frame",
      ...Object.entries(passes).map(([name, p]) => `${name}: ${p.gpuMsPerPass === null ? "—" :
        fixed(p.gpuMsPerPass) + " ms"} · ${fixed(p.callsPerFrame)} · ${fixed(p.instancesPerFrame)}`),
    ].join("\n");
    console.info("World 3D profile", { frames: this.frames, elapsedMs: this.end - this.start,
      drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight], cpuMs, domWrites, uploads, gpuMsPerFrame, gpu, passes });
    this.done = true;
  }
}

function allocator(gl, signal) {
  const resources = [];
  signal?.addEventListener("abort", () => {
    gl.useProgram(null);
    gl.bindVertexArray(null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    for (const [type, resource] of resources.reverse()) gl["delete" + type](resource);
  }, { once: true });
  return type => {
    const resource = gl["create" + type]();
    if (signal && resource) resources.push([type, resource]);
    return resource;
  };
}

export class Renderer {
  constructor(canvas, world, raid = null, signal) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true, depth: true });
    if (!gl) throw new Error("WebGL2 is required to open the 3D world.");
    this.canvas = canvas;
    this.gl = gl;
    const allocate = this.allocate = allocator(gl, signal);
    this.world = world;
    this.raid = raid;
    this.colourMode = "district";
    this.proofMarkCount = 0;
    this.layout = new LayoutTransition(world);
    this.pickPoint = new Float64Array(3);
    this.placeProgram = program(gl, layoutVertex(shader.placeVertex), shader.placeFragment, allocate);
    this.sphereProgram = program(gl, layoutVertex(shader.sphereVertex), shader.sphereFragment, allocate);
    this.pickProgram = program(gl, shader.pickVertex, shader.pickFragment, allocate);
    this.roadProgram = program(gl, layoutVertex(shader.roadVertex, "road"), shader.roadFragment, allocate);
    this.layoutTexture = allocate("Texture");
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.layoutTexture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1, 1, 0, gl.RGBA, gl.FLOAT, null);
    gl.activeTexture(gl.TEXTURE0);
    this.corners = allocate("Buffer");
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
    // The first vertex is also the zero offset used for ID points.
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 0, 1, 1, 0, 1, 1]), gl.STATIC_DRAW);
    const shapes = { cube: box(0.76), prism: hexagonalPrism(), slab: box(0.19), sphere: null,
      octahedron: octahedron(), ring: ring() };
    const gateShapes = Object.entries(shapes).map(([shape, mesh]) => [`gate-${shape}`, mesh]);
    const meshes = [...Object.entries(shapes), ...gateShapes, ["gate-ring-outline", ring(0.82)]];
    if (raid) meshes.push(["scaffold", scaffold()]);
    this.places = Object.fromEntries(meshes.map(([name, vertices]) => {
      const vao = allocate("VertexArray"), pick = allocate("VertexArray");
      const instances = allocate("Buffer"), focus = allocate("Buffer");
      gl.bindVertexArray(vao);
      if (vertices) {
        gl.bindBuffer(gl.ARRAY_BUFFER, allocate("Buffer"));
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);
        attribute(gl, 0, 3, 3, 0, 0);
      } else {
        gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
        attribute(gl, 0, 2, 2, 0, 0);
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, instances);
      attribute(gl, 1, 3, PLACE_STRIDE, 0);
      attribute(gl, 2, 4, PLACE_STRIDE, 3);
      attribute(gl, 3, 3, PLACE_STRIDE, 7);
      gl.bindBuffer(gl.ARRAY_BUFFER, focus);
      attribute(gl, 4, 1, 1, 0);
      gl.bindVertexArray(pick);
      gl.bindBuffer(gl.ARRAY_BUFFER, instances);
      attribute(gl, 1, 3, PLACE_STRIDE, 0);
      attribute(gl, 3, 3, PLACE_STRIDE, 7);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
      attribute(gl, 0, 2, 2, 0, 0);
      return [name, { vao, pick, instances, focus, vertices: vertices ? vertices.length / 3 : 1, ids: [],
        gate: name.startsWith("gate-"), sphere: vertices === null }];
    }));
    this.roads = Array.from({ length: raid ? CRITICAL_ROAD + 1 : CRITICAL_ROAD }, () => ({ buffer: allocate("Buffer"),
      base: allocate("VertexArray"), flow: allocate("VertexArray"), baseCount: 0, flowCount: 0 }));
    this.focusBuffer = allocate("Buffer");
    this.focusRoads = ["down", "up", "chain", "down", "up"].map((direction, i) =>
      ({ direction, preview: i >= 3, vao: allocate("VertexArray"), count: 0 }));
    this.focusAmount = 0;
    this.target = allocate("Framebuffer");
    this.targetColour = allocate("Texture");
    this.targetDepth = allocate("Renderbuffer");
    this.pickBytes = new Uint8Array(4);
    this.emptyVAO = allocate("VertexArray");
    this.updateTheme();
    gl.disable(gl.DITHER);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
  }

  updateTheme() {
    const css = getComputedStyle(document.documentElement);
    this.background = rgba(css.getPropertyValue("--bg").trim());
    this.roadColour = css.getPropertyValue("--road").trim();
    this.focusColours = Object.fromEntries(Object.entries(FOCUS_ROADS).map(([direction, palette]) =>
      [direction, rgba(palette[this.background[0] < 0.5 ? 1 : 0])]));
  }

  resize(cssWidth = this.canvas.clientWidth, cssHeight = this.canvas.clientHeight,
    scale = Math.min(devicePixelRatio || 1, MAX_PIXEL_RATIO)) {
    const c = this.canvas, gl = this.gl;
    const width = Math.max(1, Math.round(cssWidth * scale));
    const height = Math.max(1, Math.round(cssHeight * scale));
    if (this.targetWidth === width && this.targetHeight === height) return;
    c.width = this.targetWidth = width;
    c.height = this.targetHeight = height;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.target);
    gl.bindTexture(gl.TEXTURE_2D, this.targetColour);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.targetColour, 0);
    gl.bindRenderbuffer(gl.RENDERBUFFER, this.targetDepth);
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, width, height);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, this.targetDepth);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error("Picking framebuffer is incomplete.");
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return true;
  }

  styleOf(kind) {
    if (kind === CRITICAL_ROAD) return ["#E8B85C", 3.5, [8, 3]];
    return kind === 1 ? ["#E8B85C", Math.max(2.2, this.world.style.edges?.[1]?.[1] || 0), null] :
      this.world.style.edges?.[kind] || (kind === 2 ? ["#B0A890", 1.8, [5, 7]] : DEFAULT_EDGE);
  }

  isStone(id) {
    return this.world.nodes[id].assumed || this.raid?.assumed.has(id) || this.raid?.unverified.has(id);
  }

  packRoads(roads, glow, tinted = false) {
    const out = new Float32Array(roads.length * ROAD_STRIDE);
    roads.forEach((r, i) => {
      const stone = this.isStone(r.p) || this.isStone(r.q);
      const colour = tinted ? ROAD_COLOURS.glow : r.kind === CRITICAL_ROAD ? ROAD_COLOURS.gold :
        stone ? ROAD_COLOURS.stone :
        glow ? (r.kind === 1 ? ROAD_COLOURS.gold : ROAD_COLOURS.glow) : rgba(this.styleOf(r.kind)[0] || this.roadColour);
      out.set([r.a.x, r.a.y, r.a.z, r.b.x, r.b.y, r.b.z, r.length, r.seed, stone ? 0 : 1, ...colour,
        r.q, r.p], i * ROAD_STRIDE);
    });
    return out;
  }

  roadAttributes(vao, buffer, offset) {
    const gl = this.gl;
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    attribute(gl, 0, 3, ROAD_STRIDE, offset);
    attribute(gl, 1, 3, ROAD_STRIDE, offset + 3);
    attribute(gl, 2, 3, ROAD_STRIDE, offset + 6);
    attribute(gl, 3, 4, ROAD_STRIDE, offset + 9);
    attribute(gl, 5, 2, ROAD_STRIDE, offset + 13);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
    attribute(gl, 4, 2, 2, 0, 0);
  }

  setWorld(world, requested = this.layout.mode) {
    if (this.world === world) return;
    this.world = world;
    this.colourMode = colourFor(world, this.colourMode);
    this.layout.reset(world);
    this.switchLayout(layoutFor(world, requested), 0, true);
  }

  setRealm(world) {
    const gl = this.gl;
    this.setWorld(world);
    const base = this.roads.map(() => []), flowCapacity = this.roads.map(() => 0);
    for (const road of world.baseRoads) base[road.kind].push(road);
    if (this.raid) {
      base[CRITICAL_ROAD] = this.raid.critical.filter(r => world.visible(r.p) && world.visible(r.q))
        .map(r => ({ ...r, kind: CRITICAL_ROAD }));
    }
    for (const road of world.flowRoads) flowCapacity[road.kind]++;
    this.roads.forEach((batch, kind) => {
      const data = this.packRoads(base[kind], false);
      batch.baseCount = base[kind].length;
      batch.flowCount = 0;
      gl.bindBuffer(gl.ARRAY_BUFFER, batch.buffer);
      gl.bufferData(gl.ARRAY_BUFFER, (batch.baseCount + flowCapacity[kind]) * ROAD_STRIDE * 4, gl.DYNAMIC_DRAW);
      if (data.length) this.uploadBuffer(data, 0);
      this.roadAttributes(batch.base, batch.buffer, 0);
      this.roadAttributes(batch.flow, batch.buffer, data.length);
    });
    for (const group of Object.values(this.places)) {
      group.hadPlaces = group.ids.length > 0;
      group.ids = [];
    }
    this.hasGates = false;
    for (const id of world.ids) {
      const node = world.nodes[id], shape = placeShape(node);
      if (node.gateway) {
        this.hasGates = true;
        this.places[`gate-${shape}`].ids.push(id);
        this.places["gate-ring-outline"].ids.push(id);
      } else {
        this.places[this.raid?.scaffolds.has(id) ? "scaffold" : shape].ids.push(id);
      }
    }
    this.setPlaces();
    this.setProofMarks();
    this.setFocus(null);
    this.focusAmount = 0;
  }

  setProofMarks() {
    const { gl, world } = this;
    const marks = world.fogMarks.filter(({ id }) => world.visible(id));
    this.proofMarkCount = marks.length;
    if (!marks.length) return;
    if (!this.proofMarkProgram) {
      this.proofMarkProgram = program(gl, layoutVertex(shader.fogVertex, "proof"), shader.fogFragment, this.allocate);
      this.proofMarkVAO = this.allocate("VertexArray");
      this.proofMarkBuffer = this.allocate("Buffer");
      gl.bindVertexArray(this.proofMarkVAO);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
      attribute(gl, 0, 2, 2, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.proofMarkBuffer);
      attribute(gl, 1, 3, 7, 0);
      attribute(gl, 2, 3, 7, 3);
      attribute(gl, 5, 1, 7, 6);
    }
    const data = new Float32Array(marks.length * 7);
    marks.forEach(({ id, density, dashed }, i) => {
      const node = world.nodes[id];
      data.set([node.x, node.y, node.z, this.placeSize(node, appearanceKind(node), this.raid?.scaffolds.has(id)),
        density, Number(dashed), id], i * 7);
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, this.proofMarkBuffer);
    this.uploadBuffer(data);
  }

  placeSize(n, kind, scaffold) {
    const radius = n.kind === "theorem" ? 2.6 : this.world.style.sizes?.[n.role] ?? ({ top: 9, chain: 4.5 }[n.role] ||
      ({ Theorem: 4, Axiom: 7, Bedrock: 2.4 }[kind] || 2.6));
    return scaffold ? Math.max(radius, 7) : radius;
  }

  setColour(mode) {
    if (mode === this.colourMode) return false;
    this.colourMode = mode;
    this.setPlaces();
    return true;
  }

  setPlaces() {
    const gl = this.gl, { nodes, style, composition } = this.world;
    const dark = this.background[0] < 0.5, mode = this.colourMode;
    const areaColours = mode === "area" ? composition.areas.map(([, angle]) => foundationAreaColour(angle, dark)) : [];
    const sizeColours = new Map();
    const colours = new Map(Object.entries({ ...NODE_COLOURS,
      ...Object.fromEntries((style.legend || []).map(([k, c]) => [k, c])), ...style.colours }));
    const shades = new Map();
    const scaffoldColour = rgba(SCAFFOLD), stoneColour = rgba(DIM_STONE);
    for (const [shape, group] of Object.entries(this.places)) {
      if (!group.ids.length && !group.hadPlaces) continue;
      const data = new Float32Array(group.ids.length * PLACE_STRIDE);
      group.ids.forEach((id, i) => {
        const n = nodes[id], kind = appearanceKind(n);
        if (group.gate) {
          const outline = shape === "gate-ring-outline";
          const accent = this.background[0] < 0.5 ? "#f5cc79" : "#785018";
          data.set([n.x, n.y, n.z, ...rgba(accent), outline ? -10 : -4.5, id + 1, outline ? -1 : 1], i * PLACE_STRIDE);
          return;
        }
        const value = colours.get(n.role) || colours.get(kind.toLowerCase()) || NODE_COLOURS.result;
        const shade = n.kind === "theorem" && /^(top\d*|chain)$/.test(n.role) ? "Theorem" : kind;
        const key = shade + value;
        if (!shades.has(key)) shades.set(key, placeColour(value, shade));
        const stone = this.isStone(id);
        let colour = shape === "scaffold" ? scaffoldColour : stone ? stoneColour : shades.get(key);
        if (n.composition && mode !== "district" && !stone && shape !== "scaffold") {
          const [size, area] = n.composition;
          if (mode === "size" && !sizeColours.has(size)) {
            sizeColours.set(size, foundationSizeColour(composition.sizeFraction(size), dark));
          }
          const rgb = mode === "size" ? sizeColours.get(size) : areaColours[area];
          colour = [...rgb, colour[3]];
        }
        const size = this.placeSize(n, kind, shape === "scaffold");
        const weight = shape === "scaffold" ? 1 : stone ? 0.58 : 1;
        data.set([n.x, n.y, n.z, ...colour, size, id + 1, weight], i * PLACE_STRIDE);
      });
      gl.bindBuffer(gl.ARRAY_BUFFER, group.instances);
      this.uploadBuffer(data);
    }
  }

  setFocus(focus, selection, preview) {
    const gl = this.gl, { world } = this;
    for (const group of Object.values(this.places)) {
      if (!group.ids.length) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, group.focus);
      this.uploadBuffer(Float32Array.from(group.ids, id =>
        id === preview?.id ? 3 : id === selection?.id ? 2 : focus?.ids.has(id) ? 1 : 0));
    }
    const roads = this.focusRoads.map(() => []);
    const chain = new Map(selection?.chain.slice(1).map((id, i) => [selection.chain[i], id]));
    for (const road of focus?.roads ?? []) {
      if (chain.get(road.p) !== road.q) roads[roadDirection(road, focus) === "down" ? 0 : 1].push(road);
    }
    for (const [p, q] of chain) {
      const road = world.incident[p].find(r => r.p === p && r.q === q);
      if (road) roads[2].push(road);
    }
    if (preview && selection) {
      const down = preview.direction === "down";
      const [p, q] = down ? [selection.id, preview.id] : [preview.id, selection.id];
      const road = world.incident[p].find(r => r.p === p && r.q === q);
      if (road) roads[down ? 3 : 4].push(road);
    }
    const packed = this.packRoads(roads.flat(), false, true);
    if (packed.length) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.focusBuffer);
      this.uploadBuffer(packed);
    }
    let offset = 0;
    this.focusRoads.forEach((batch, i) => {
      batch.count = roads[i].length;
      if (batch.count) this.roadAttributes(batch.vao, this.focusBuffer, offset);
      offset += batch.count * ROAD_STRIDE;
    });
  }

  setFlow(roads) {
    const gl = this.gl, groups = this.roads.map(() => []);
    for (const road of roads) if (!this.isStone(road.p) && !this.isStone(road.q)) groups[road.kind].push(road);
    this.hasFlow = groups.some(group => group.length);
    this.roads.forEach((batch, kind) => {
      batch.flowCount = groups[kind].length;
      if (!batch.flowCount) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, batch.buffer);
      this.uploadBuffer(this.packRoads(groups[kind], true), batch.baseCount * ROAD_STRIDE * 4);
    });
  }

  switchLayout(mode, now, reduced) {
    const { gl, layout, profile, world } = this;
    if (!layout.switchTo(mode, world.layouts.get(mode), now, reduced)) return false;
    const height = Math.ceil(2 * world.nodes.length / LAYOUT_TEXTURE_WIDTH);
    const size = height * LAYOUT_TEXTURE_WIDTH * 4;
    if (this.layoutPixels?.length !== size) this.layoutPixels = new Float32Array(size);
    const pixels = this.layoutPixels, { from, to } = layout;
    for (let i = 0; i < world.nodes.length; i++) {
      for (let axis = 0; axis < 3; axis++) {
        pixels[8 * i + axis] = from[3 * i + axis];
        pixels[8 * i + 4 + axis] = to[3 * i + axis];
      }
    }
    const before = profile ? performance.now() : 0;
    gl.activeTexture(gl.TEXTURE1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, LAYOUT_TEXTURE_WIDTH, height, 0, gl.RGBA, gl.FLOAT, pixels);
    gl.activeTexture(gl.TEXTURE0);
    if (profile) {
      profile.cpu.upload += performance.now() - before;
      profile.uploads++;
    }
    return true;
  }

  layoutUniforms(u) {
    const { gl, layout } = this;
    gl.uniform1i(u.uLayout, 1);
    gl.uniform1i(u.uClassic, layout.classic);
    gl.uniform1f(u.uLayoutProgress, layout.progress);
  }

  uploadBuffer(data, offset, target = this.gl.ARRAY_BUFFER) {
    const { gl, profile } = this;
    const before = profile ? performance.now() : 0;
    if (offset === undefined) gl.bufferData(target, data, gl.DYNAMIC_DRAW);
    else gl.bufferSubData(target, offset, data);
    if (profile) {
      profile.cpu.upload += performance.now() - before;
      profile.uploads++;
    }
  }

  drawRoads(view, time, flow) {
    const gl = this.gl, { width, height } = this.canvas;
    const u = cameraUniforms(gl, view, this.roadProgram, width, height), scale = width / view.width;
    this.layoutUniforms(u);
    gl.uniform1i(u.uFlow, flow);
    gl.uniform1f(u.uTime, time);
    gl.uniform2f(u.uSpeedStreak, this.world.speed, this.world.streak);
    gl.uniform4f(u.uTint, 0, 0, 0, 0);
    gl.uniform1f(u.uOpacity, 1 - this.focusAmount * (flow ? 1 : 0.85));
    if (!flow && this.focusAmount) gl.depthMask(false);
    if (!flow || this.focusAmount < 1) this.roads.forEach((batch, kind) => {
      const count = flow ? batch.flowCount : batch.baseCount;
      if (!count) return;
      const [, width, dash] = this.styleOf(kind);
      gl.uniform1f(u.uRoadWidth, (flow ? (kind === 1 ? 7 : 5) : width) * scale);
      gl.uniform2f(u.uDash, (dash?.[0] || 0) * scale, (dash?.[1] || 0) * scale);
      gl.bindVertexArray(flow ? batch.flow : batch.base);
      this.drawInstances(gl.TRIANGLE_STRIP, 4, count);
    });
    if (!this.focusAmount) return;
    if (!flow) gl.depthMask(true);
    if (flow) gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.uniform1f(u.uOpacity, this.focusAmount);
    for (const { direction, preview, vao, count } of this.focusRoads) {
      if (!count || (flow && preview)) continue;
      const [, , width, dash] = FOCUS_ROADS[direction];
      gl.uniform4fv(u.uTint, this.focusColours[direction]);
      gl.uniform1f(u.uRoadWidth, (flow ? 5 : preview ? width + 3 : width) * scale);
      gl.uniform2f(u.uDash, (dash?.[0] || 0) * scale, (dash?.[1] || 0) * scale);
      gl.bindVertexArray(vao);
      this.drawInstances(gl.TRIANGLE_STRIP, 4, count);
    }
  }

  drawInstances(mode, vertices, instances) {
    const pass = this.profile?.pass;
    if (pass) {
      pass.calls++;
      pass.instances += instances;
    }
    this.gl.drawArraysInstanced(mode, 0, vertices, instances);
  }

  draw(view, time, flow, transition = null) {
    const gl = this.gl, { width, height } = this.canvas;
    const profile = this.profile;
    gl.viewport(0, 0, width, height);
    gl.clearColor(...this.background);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    const opacity = transition?.opacity ?? 0;
    const full = opacity < 1 && this.fullShown;
    if (opacity < 1) {
      const compass = this.world.compassFor(this.layout.mode);
      if (compass) this.drawCompass(view, compass, 1 - opacity);
      if (full) {
        // Under everything and without depth: the summit, its roads and the gold chain draw over it.
        profile?.beginPass("whole proof");
        gl.depthMask(false);
        this.drawFull(view);
        gl.depthMask(true);
        profile?.endPass();
      }
      profile?.beginPass("roads");
      this.drawRoads(view, time, false);
      profile?.endPass();
      profile?.beginPass("meshes");
      this.drawPlaces(view, false);
      profile?.endPass();
      profile?.beginPass("spheres");
      this.drawPlaces(view, true);
      profile?.endPass();
      if (this.colourMode !== "district") {
        gl.depthMask(false);
        profile?.beginPass("place outlines");
        this.drawPlaces(view, false, false, 0, true);
        profile?.endPass();
        gl.depthMask(true);
      }
      if (flow) {
        gl.depthMask(false);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
        profile?.beginPass("flow");
        this.drawRoads(view, time, true);
        profile?.endPass();
        gl.depthMask(true);
      }
      if (this.proofMarkCount) {
        profile?.beginPass("proof marks");
        this.drawProofMarks(view);
        profile?.endPass();
      }
      if (full && this.full.selected >= 0) {
        // A selected whole-proof place is drawn once more on top, so the summit never hides it.
        gl.disable(gl.DEPTH_TEST);
        this.drawFull(view, true);
        gl.enable(gl.DEPTH_TEST);
      }
    }
    if (this.hasGates && (this.showGates !== false || opacity > 0)) {
      profile?.beginPass("gateways");
      gl.disable(gl.DEPTH_TEST);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      if (opacity < 1 && this.showGates !== false) {
        this.drawPlaces(view, false, true);
        this.drawPlaces(view, true, true);
      }
      if (opacity > 0 && opacity < 1) {
        const fade = this.fadeProgram ||= program(gl, shader.fadeVertex, shader.flatFragment, this.allocate);
        gl.useProgram(fade.result);
        gl.uniform4f(fade.uniforms.uColour, this.background[0], this.background[1], this.background[2], opacity);
        gl.bindVertexArray(this.emptyVAO);
        this.drawInstances(gl.TRIANGLES, 3, 1);
      }
      if (opacity > 0) {
        this.drawPlaces(view, false, true, transition.id + 1);
        this.drawPlaces(view, true, true, transition.id + 1);
      }
      gl.enable(gl.DEPTH_TEST);
      profile?.endPass();
    }
    gl.disable(gl.BLEND);
  }

  drawCompass(view, compass, opacity) {
    const gl = this.gl;
    this.compassProgram ||= program(gl, compassVertex, shader.flatFragment, this.allocate);
    const u = cameraUniforms(gl, view, this.compassProgram, this.canvas.width, this.canvas.height);
    const ink = this.background[0] < 0.5 ? 0.92 : 0.24;
    gl.uniform3f(u.uRing, compass.x, compass.z, compass.radius);
    gl.uniform4f(u.uColour, ink, ink, ink, 0.33 * opacity);
    gl.bindVertexArray(this.emptyVAO);
    gl.depthMask(false);
    this.drawInstances(gl.LINE_LOOP, COMPASS_VERTICES, 1);
    gl.depthMask(true);
  }

  drawProofMarks(view) {
    const gl = this.gl;
    const u = cameraUniforms(gl, view, this.proofMarkProgram, view.width, view.height);
    this.layoutUniforms(u);
    gl.uniform1f(u.uSpan, view.span);
    gl.uniform1f(u.uFocal, view.focal);
    gl.uniform1i(u.uRoam, view.roam);
    const ink = this.background[0] < 0.5 ? 0.93 : 0.19;
    gl.uniform3f(u.uOutline, ink, ink, ink);
    gl.bindVertexArray(this.proofMarkVAO);
    gl.depthMask(false);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    this.drawInstances(gl.TRIANGLE_STRIP, 4, this.proofMarkCount);
    gl.depthMask(true);
  }

  // The whole-proof layer: `places` is a FullPlaces (full.js) that may still be growing; updateFull() uploads what
  // came in since the last call. Two buffers (positions, district index) with room for the whole file, one draw call.
  setFull(places) {
    const gl = this.gl;
    if (!this.fullGL) {
      const vao = this.allocate("VertexArray"), pick = this.allocate("VertexArray");
      const points = this.allocate("Buffer"), districts = this.allocate("Buffer");
      this.fullGL = { vao, pick, points, districts,
        program: program(gl, fullVertex, fullFragment, this.allocate),
        pickProgram: program(gl, fullPickVertex, shader.pickFragment, this.allocate) };
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, points);
      attribute(gl, 0, 3, 3, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, districts);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 1, gl.UNSIGNED_BYTE, false, 1, 0);
      gl.vertexAttribDivisor(1, 0);
      gl.bindVertexArray(pick);
      gl.bindBuffer(gl.ARRAY_BUFFER, points);
      attribute(gl, 0, 3, 3, 0, 0);
      gl.bindVertexArray(null);
    }
    this.full = { places, count: 0, capacity: 0, selected: -1,
      palette: new Float32Array(3 * FULL_PALETTE).fill(0.6) };
    places.palette.colours.slice(0, FULL_PALETTE).forEach((colour, i) =>
      this.full.palette.set(rgba(colour).slice(0, 3), 3 * i));
    this.updateFull();
  }

  updateFull() {
    const { gl, full, fullGL } = this;
    if (!full) return false;
    const { places } = full, from = full.count, to = places.count;
    if (places.capacity !== full.capacity) {
      // First upload, or the arrays grew: give the buffers room for all of it and send everything so far.
      full.capacity = places.capacity;
      gl.bindBuffer(gl.ARRAY_BUFFER, fullGL.points);
      this.uploadBuffer(places.positions);
      gl.bindBuffer(gl.ARRAY_BUFFER, fullGL.districts);
      this.uploadBuffer(places.districts);
    } else if (to > from) {
      gl.bindBuffer(gl.ARRAY_BUFFER, fullGL.points);
      this.uploadBuffer(places.positions.subarray(3 * from, 3 * to), 12 * from);
      gl.bindBuffer(gl.ARRAY_BUFFER, fullGL.districts);
      this.uploadBuffer(places.districts.subarray(from, to), from);
    }
    full.count = to;
    return to > from;
  }

  clearFull() {
    this.full = null;
  }

  selectFull(index) {
    if (this.full) this.full.selected = index;
  }

  // The layer shows on the whole world in the classic layout (its positions have no other layout).
  get fullShown() {
    return Boolean(this.full?.count) && this.layout.classic && this.fullVisible !== false;
  }

  drawFull(view, selectedOnly = false) {
    const gl = this.gl, { full } = this, { program: p } = this.fullGL;
    const u = cameraUniforms(gl, view, p, view.width, view.height);
    gl.uniform3fv(u["uPalette[0]"], full.palette);
    gl.uniform3f(u.uBackground, this.background[0], this.background[1], this.background[2]);
    gl.uniform1f(u.uSpan, view.span);
    gl.uniform1f(u.uFocal, view.focal);
    gl.uniform1i(u.uRoam, view.roam);
    gl.uniform1f(u.uPixelRatio, this.canvas.width / view.width);
    gl.uniform1i(u.uSelected, full.selected);
    gl.bindVertexArray(this.fullGL.vao);
    const pass = this.profile?.pass;
    if (selectedOnly) {
      if (full.selected < 0 || full.selected >= full.count) return;
      if (pass) { pass.calls++; pass.instances++; }
      gl.drawArrays(gl.POINTS, full.selected, 1);
      return;
    }
    if (pass) { pass.calls++; pass.instances += full.count; }
    gl.drawArrays(gl.POINTS, 0, full.count);
  }

  drawPlaces(view, spheres, gates = false, only = 0, outline = false) {
    const gl = this.gl;
    const u = cameraUniforms(gl, view, spheres ? this.sphereProgram : this.placeProgram, view.width, view.height);
    this.layoutUniforms(u);
    gl.uniform1f(u.uSpan, view.span);
    gl.uniform1f(u.uFocal, view.focal);
    gl.uniform1i(u.uRoam, view.roam);
    gl.uniform1f(u.uFocus, this.focusAmount);
    gl.uniform1f(u.uOnlyPlace, only);
    const rim = this.background[0] < 0.5 ? 0.94 : 0.16;
    gl.uniform4f(u.uRim, rim, rim, rim, Number(outline || (spheres && !gates && this.colourMode !== "district")));
    if (spheres) gl.uniform1f(u.uPixelRatio, this.canvas.width / view.width);
    for (const group of Object.values(this.places)) {
      if (!group.ids.length || group.gate !== gates || group.sphere !== spheres) continue;
      gl.bindVertexArray(group.vao);
      this.drawInstances(spheres ? gl.POINTS : gl.TRIANGLES, group.vertices, group.ids.length);
    }
  }

  pick(view, x, y) {
    if (x < 0 || y < 0 || x >= view.width || y >= view.height) return -1;
    if (!this.layout.classic) {
      // In a dense cluster, rank (depth) only breaks a screen-distance tie.
      const point = this.pickPoint;
      let gateway = -1, gateDistance = 12 * 12;
      let best = -1, distance = 12 * 12, depth = Infinity;
      for (const id of this.world.ids) {
        if (this.showGates === false && this.world.nodes[id].gateway) continue;
        if (!projectLayout(this.world.nodes[id], view, this.layout, id, point)) continue;
        if (fogAmount(view, point[2]) >= 0.98) continue; // past the draw distance
        const next = (point[0] - x) ** 2 + (point[1] - y) ** 2;
        if (this.world.nodes[id].gateway && next < gateDistance) {
          gateway = id;
          gateDistance = next;
        }
        if (next < distance || (best >= 0 && next === distance && point[2] < depth)) {
          best = id;
          distance = next;
          depth = point[2];
        }
      }
      return gateway >= 0 ? gateway : best;
    }
    const gl = this.gl, { width, height } = this.canvas;
    const px = Math.floor(x * width / view.width), py = height - 1 - Math.floor(y * height / view.height);
    this.profile?.beginPass("picking");
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.target);
    gl.viewport(0, 0, width, height);
    gl.enable(gl.SCISSOR_TEST);
    gl.scissor(px, py, 1, 1);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (this.fullShown) {
      // Whole-proof places first; then the depth is cleared so a summit place under the pointer always wins.
      const { pickProgram } = this.fullGL;
      const f = cameraUniforms(gl, view, pickProgram, width, height);
      gl.uniform1f(f.uPickDiameter, 8 * width / view.width);
      gl.uniform1i(f.uBase, this.world.nodes.length);
      gl.bindVertexArray(this.fullGL.pick);
      gl.drawArrays(gl.POINTS, 0, this.full.count);
      gl.clear(gl.DEPTH_BUFFER_BIT);
    }
    const u = cameraUniforms(gl, view, this.pickProgram, width, height);
    gl.uniform1f(u.uPickDiameter, 24 * width / view.width);
    for (const group of Object.values(this.places)) if (group.ids.length && !group.gate) {
      gl.bindVertexArray(group.pick);
      this.drawInstances(gl.POINTS, 1, group.ids.length);
    }
    if (this.hasGates && this.showGates !== false) {
      gl.disable(gl.DEPTH_TEST);
      const gate = this.places["gate-ring-outline"];
      gl.bindVertexArray(gate.pick);
      this.drawInstances(gl.POINTS, 1, gate.ids.length);
      gl.enable(gl.DEPTH_TEST);
    }
    this.profile?.endPass();
    gl.readPixels(px, py, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this.pickBytes);
    gl.disable(gl.SCISSOR_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const [r, g, b] = this.pickBytes;
    return (r + g * 256 + b * 65536) - 1;
  }

  shaderPhase(view, time, road, t) {
    const gl = this.gl;
    this.phaseProgram ||= program(gl, shader.phaseVertex, shader.phaseFragment, this.allocate);
    const { result, uniforms: u } = this.phaseProgram;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.target);
    gl.viewport(0, 0, 1, 1);
    gl.disable(gl.DEPTH_TEST);
    // Set the road pass to the same camera before each independent phase probe.
    cameraUniforms(gl, view, this.roadProgram, view.width, view.height);
    gl.useProgram(result);
    gl.uniform1f(u.uTime, time);
    gl.uniform1f(u.uSpeed, this.world.speed);
    gl.uniform2f(u.uRoad, road.length, road.seed);
    gl.uniform1f(u.uT, t);
    gl.uniform1f(u.uTail, Math.min(0.5, this.world.streak / road.length));
    gl.bindVertexArray(this.emptyVAO);
    gl.drawArrays(gl.POINTS, 0, 1);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, this.pickBytes);
    gl.enable(gl.DEPTH_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return (this.pickBytes[0] + this.pickBytes[1] * 256) / 10000;
  }
}

const esc = t => String(t).replace(/[&<>"']/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const labelOf = n => `${n.name} · ${kindOf(n)} · rank ${n.rank}${n.info ? " . " + n.info : ""}`;
const conditionalSuffix = n => isConditional(n) ? " · " + conditionalText(n) : "";
const METRIC_INFO = "Height is the rank. Distance on the ground means shared foundations: two places are close when they stand mostly on the same places of Mathlib, and far apart when they stand on mostly different ones. Left, right and depth have no meaning of their own, and two dimensions keep only the coarse picture, so a short distance is a hint, not a proof; the exact distance is in the data.";

const LAYOUT_INFO = new Map([
  ["metric", METRIC_INFO],
  ["aligned", "Height is the rank. Near means similar foundations. This layout turns the shared-foundations picture so the areas lean towards their compass directions. In a band-shaped world that lean is weak."],
  ["compass", "Height is the rank. Direction means what a place rests on, with the same compass for every world. Nearby places have similar mixes of foundation areas."],
  ["residual", "Height is the rank. Nearness on the ground shows what depth and foundation size do not already say. This view takes out the share of foundation distance explained by differences in rank and foundation size."],
  ["polar", "Height is the rank. The angle is the main foundation area, and the edge means one area only. Places with the same main area and the same mixedness coincide."],
]);

function layoutInfo(world, mode) {
  const info = world.style.info || DEFAULT_INFO;
  if (mode === "classic") return info;
  const record = world.scene.layouts?.[mode];
  const stress = record?.measures?.stress1_scaled ?? record?.stress;
  const spearman = record?.measures?.spearman ?? record?.spearman;
  return [...info.filter(line => !line.startsWith("Height:") && !line.startsWith("Disc:")),
    ...(world.grouped ? ["Districts group places declared in the same group of Mathlib modules."] : []),
    ...(LAYOUT_INFO.has(mode) ? [LAYOUT_INFO.get(mode)] : []),
    ...(Number.isFinite(stress) && Number.isFinite(spearman) ? [`Stress (scaled) ${stress} · Spearman ${spearman}`] : [])];
}

const DEFAULT_INFO = [
  "Vertex: a place, one Lean declaration of Mathlib (a definition, lemma or theorem the kernel accepted).",
  'Edge: "stands on": the upper place\'s statement or proof uses the lower one directly (instances and other plumbing folded away).',
  "Height: the mathematical rank, the longest chain of places below.",
  "Bold gold marks the selected place's longest chain down.",
];

// Map facts (28.11): a small block over the map that says, for the current layout and colours, what height, the ground
// and colour mean. The layouts other than classic take their words from LAYOUT_INFO. What the classic ground means
// depends on the tool that made the world's file; groundKind() recognises each one from the file itself:
// * "summit" (world/summit_world.py, rh): `format` mathrpg-summit/1; the ground is the Jaccard layout of the whole
//   library, and the world's own info says so (its "Height:" line, used as written).
// * "ring" (world/reciprocity.py scene3d: reciprocity, flt): district discs on a ring of radius 70 in ladder order;
//   a place's spot on its disc comes from a hash of its name; bridges sit between the districts they stand on.
// * "layered" (world/topology.py scene: ivt and the catalogue worlds): x is the place's slot in its rank, ordered by
//   barycentre sweeps to cut road crossings; z is the index of its first name part in alphabetical order times 0.6.
//   Recognised by checking exactly that: y = 1.5 × rank and z = 0.6 × namespace index for every place.
// * anything else: the file does not say, and the block says so.
const isFactPlace = node => !node.gateway && !["bedrock", "axiom", "anchor"].includes(node.role);
const GROUND_TEXT = {
  layered: "Left-right is the order inside each rank, chosen so that roads cross less (barycentre sweeps); it means " +
    "nothing by itself. Depth is the first part of the name: one row per namespace, in alphabetical order.",
  ring: "Each disc is a district (one group of Lean modules), set on a ring in ladder order from quadratic " +
    "reciprocity to FLT. Where a place sits on its disc means nothing; bridges lie between the districts they stand on.",
  unknown: "How left-right and depth were made is not recorded in this world's file.",
};

export function groundKind(scene) {
  if (scene.format === "mathrpg-summit/1") return "summit";
  const places = scene.nodes.filter(isFactPlace);
  if (!places.length) return "unknown";
  if (scene.style?.navigate === "group" && places.some(node => node.role === "bridge" || /^d\d+$/.test(node.role))) {
    return "ring";
  }
  const heads = [...new Set(places.map(node => node.name.split(".")[0]))].sort();
  const row = new Map(heads.map((head, i) => [head, Math.round(i * 0.6 * 1000) / 1000]));
  return places.every(node => Math.abs(node.y - node.rank * 1.5) < 1e-6 &&
    Math.abs(node.z - row.get(node.name.split(".")[0])) < 1e-6) ? "layered" : "unknown";
}

const firstSentences = (text, count) => (text.match(/[^.!?]+(?:[.!?](?=\s|$)|$)\s*/g) ?? [text])
  .slice(0, count).join("").trim();
const capital = text => text.charAt(0).toUpperCase() + text.slice(1);

// What left-right and depth mean in `mode`, in one or two sentences.
export function groundFact(scene, mode, kind = groundKind(scene)) {
  if (mode !== "classic") {
    const info = LAYOUT_INFO.get(mode);
    return info ? firstSentences(info.replace(/^Height is the rank\.\s*/, ""), 2) : GROUND_TEXT.unknown;
  }
  if (kind === "summit") {
    const line = (scene.style?.info ?? []).find(text => /^Height:[^.]*\.\s*Left-right and depth:/.test(text));
    return line ? line.replace(/^Height:[^.]*\.\s*/, "") : GROUND_TEXT.unknown;
  }
  return GROUND_TEXT[kind] ?? GROUND_TEXT.unknown;
}

export function colourFact(scene, colourMode, kind = groundKind(scene)) {
  if (colourMode === "size") return "Foundation size: how many places a place stands on, on a log scale (steps in the Key).";
  if (colourMode === "area") return "Dominant area: the area of Mathlib most of a place's foundations come from.";
  const line = (scene.style?.info ?? []).find(text => text.startsWith("Colour:"));
  if (line) return capital(firstSentences(line.replace(/^Colour:\s*/, ""), 1));
  if (kind === "ring") return "The district, one group of Lean modules; the Key names them.";
  return "As listed in the Key.";
}

// What height means on this world. A layered catalogue world carries a `height` record (world/world_heights.py): it
// is drawn from a cone export, so its ranks are counted inside the map and run lower than in all of Mathlib.
export function heightFact(scene) {
  const h = scene.height, number = value => value.toLocaleString("en");
  if (!h) return "The rank: the length of the longest chain of places below.";
  const reach = h.depth === 1 ? "one step" : `${h.depth} steps`;
  const compare = h.top_rank === h.mathlib_rank ? `the top's rank, ${h.top_rank}, is the same in all of Mathlib`
    : `the top is at rank ${h.top_rank} here and ${h.mathlib_rank} in all of Mathlib`;
  return `The rank inside this map. The map stops ${reach} of Lean's own dependencies below ` +
    `${h.roots === 1 ? "the top" : "its results"} (instances and other plumbing count as steps, and the map folds them ` +
    "away), and a " +
    `place at that rim keeps none of its own foundations, so chains are counted only among the places drawn: ${compare}. ` +
    `In Mathlib the top stands on ${number(h.mathlib_places)} places; ${number(h.shown_below_top)} of them are drawn.`;
}

// The rows of the world's Map facts block: [term, text].
export function worldFacts(world, { mode = "classic", colourMode = "district", full = null, raid = false } = {}) {
  const scene = world.scene, kind = groundKind(scene), number = value => value.toLocaleString("en");
  let places = 0, ground = 0, low = Infinity, high = -Infinity;
  for (const node of world.nodes) {
    if (node.gateway || node.role === "anchor") continue;
    if (node.role === "bedrock" || node.role === "axiom") {
      ground++;
      continue;
    }
    places++;
    low = Math.min(low, node.rank);
    high = Math.max(high, node.rank);
  }
  let placesText = `${number(places)} shown`;
  if (ground) placesText += `, and ${number(ground)} of Lean's ground below rank 0`;
  if (full?.count) {
    placesText += ` + ${number(full.count)} whole-proof places` + (mode === "classic" ? "" : " (classic layout only)");
    for (let i = 0; i < full.count; i++) low = Math.min(low, full.places.ranks[i]);
  }
  const rows = [
    ["Places", placesText],
    ["Roads", `${number(world.roads.length)}, each a direct use: the upper place stands on the lower`],
    ...(places ? [["Rank", `${number(low)} to ${number(high)}`]] : []),
    ["Height", heightFact(scene)],
    [`Layout (${LAYOUT_NAMES.get(mode) || mode})`, groundFact(scene, mode, kind)],
    ["Colour", colourFact(scene, colourMode, kind)],
  ];
  if (raid) rows.push(["Raid", "Open quests and the places resting on them are marked; the Key shows how."]);
  return rows;
}

// The rows of the atlas's Map facts block. Positions: world/catalogue.py mds_positions (classical MDS of the Jaccard
// distance between world closures); roads: each world's NEAREST = 4 nearest and the HUBS ivt and reciprocity, where
// the pair has gateways and both worlds have a scene; disc radius 2 + 0.72 log2(1 + places) (AtlasFrame).
export function atlasFacts(atlas, groups, view = {}) {
  const number = value => value.toLocaleString("en");
  const islands = view.grouping && atlas.islands?.get(view.grouping);
  const tallest = Math.max(0, ...atlas.catalogue.map(region => region.statementRank ?? 0));
  const shown = view.roads === undefined || view.roads === "all" ? "all are shown" : view.roads === 0 ?
    "shown: only the roads of the selected world" :
    `shown: each world's ${view.roads} with the most gateways (not counting IVT and Reciprocity), and every road of the selected world`;
  const positioned = atlas.catalogue.filter(region => region.position).length;
  const without = atlas.catalogue.length - positioned, stress = atlas.layout?.stress1;
  const names = groups.map(group => group.replace(/^Mathlib\./, "").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase())
    .map(name => name === "core" ? "Core (outside Mathlib)" : capital(name));
  return [
    ["Worlds", `${number(positioned)} on the map` + (without ? `; ${number(without)} without mapped places (listed above it)` : "")],
    ...(islands ? [["Regions", `${islands.label}: ${number(islands.regions.length)} islands` +
      (view.grouping === "folder" ? "; folders with fewer than four worlds are gathered under Other." : ".")]] : []),
    ["Roads", `${number(atlas.roads.length)}: each world to its four nearest by the distance below, and IVT and ` +
      `Reciprocity to every world, where the two share a gateway; ${shown}.`],
    ["Disc", "One world: a result with every Mathlib place it stands on. Size grows with the logarithm of its places."],
    ["Position", (islands ? "Inside an island: classical MDS" : "Classical MDS") +
      " of the Jaccard distance between worlds (1 − shared places ÷ all places of the two): " +
      "worlds that stand on much the same places lie close." +
      (islands ? " Islands lie by the mean distance between their worlds, spread until none overlap." : "") +
      (Number.isFinite(stress) ? ` Two dimensions keep only part of it (whole-map stress ${stress.toFixed(2)}), so nearness is a hint.` : "")],
    ...(tallest ? [["Height", `In 3D a disc stands at the rank of its own statement in Mathlib (the tallest: ${number(tallest)}); ` +
      "2D is the flat map seen from above."], ["Draw distance", "Only in 3D: far discs dim, and their names and roads fade."]] : []),
    ["Colour", `The group of Mathlib most of its places come from: ${names.join(", ")}; grey: none of these.`],
    ["Fog", "A triangle in fog is a statement whose proof is not in Mathlib at this pin."],
  ];
}

// The Map facts block (#map-facts): on by default, the Map facts toggle shows or hides it (saved as mapFacts), and its
// heading folds it to one line (folded at the start on a narrow map). The frame rate is aria-hidden, so it never
// reaches a screen reader; the block itself is not live.
function mapFacts(root, settings, remember, keyLabel, openKey, signal, folded = false) {
  const $ = id => root.querySelector("#" + id);
  const box = $("map-facts"), toggle = $("facts-toggle"), fold = $("map-facts-fold"), body = $("map-facts-body");
  const list = $("map-facts-list"), name = $("map-facts-name"), rate = $("map-facts-fps"), key = $("map-facts-key");
  // The Key panel (bottom left) keeps clear of the block: its height is a CSS variable on the block's parent
  // (viewer.css). Set it whenever the block may have changed, not only on a resize: the block moves between the atlas
  // and the world's map, and a block at its maximum height keeps its size from one world to the next (28.11 audit:
  // the variable was missing and the Key covered the block's lower part).
  const sync = () => box.parentElement?.style.setProperty("--facts-height", box.hidden ? "0px" : `${box.offsetHeight}px`);
  // Now (offsetHeight lays the block out) and once more after the next frame (fonts, the frame-rate line); a page
  // that is not being painted runs no frame callbacks and no ResizeObserver, so the first call must not wait.
  const later = () => {
    sync();
    globalThis.requestAnimationFrame?.(() => { if (!signal?.aborted) sync(); });
  };
  const show = on => {
    box.hidden = !on;
    toggle.setAttribute("aria-pressed", on);
    later();
  };
  show(settings.mapFacts !== false);
  toggle.onclick = () => {
    const on = box.hidden;
    show(on);
    remember("mapFacts", on);
  };
  const setFold = open => {
    fold.setAttribute("aria-expanded", open);
    body.hidden = !open;
    later();
  };
  const width = box.parentElement?.clientWidth;
  setFold(!(folded || (width && width < 560)));
  fold.onclick = () => setFold(fold.getAttribute("aria-expanded") !== "true");
  key.textContent = keyLabel;
  key.onclick = openKey;
  if (typeof ResizeObserver === "function") {
    const watch = new ResizeObserver(sync);
    watch.observe(box);
    signal?.addEventListener("abort", () => watch.disconnect(), { once: true });
  }
  let shownRate = "";
  return {
    get shown() { return !box.hidden; },
    link(label) { if (key.textContent !== label) key.textContent = label; },
    describe(title, rows) {
      name.textContent = title;
      list.replaceChildren(...rows.flatMap(([term, text]) => {
        const dt = document.createElement("dt"), dd = document.createElement("dd");
        dt.textContent = term;
        dd.textContent = text;
        return [dt, dd];
      }));
      if (globalThis.location?.pathname.includes("/play/")) {
        const dt = document.createElement("dt"), dd = document.createElement("dd"), a = document.createElement("a");
        dt.textContent = "Claims";
        a.href = "#/stories";
        a.textContent = "Aphorisms about these maps, measured";
        dd.append(a);
        list.append(dt, dd);
      }
      later();
    },
    rate(fps) {
      const text = `${Math.round(fps)} fps`;
      if (text !== shownRate) rate.textContent = shownRate = text;
    },
  };
}

function sameView(a, b) {
  return b && a.width === b.width && a.height === b.height && a.focal === b.focal &&
    a.distance === b.distance && a.near === b.near && a.far === b.far && a.roam === b.roam &&
    a.drawDistance === b.drawDistance && a.fit === b.fit &&
    a.origin.every((value, i) => value === b.origin[i]) &&
    a.axes.every((axis, i) => axis.every((value, j) => value === b.axes[i][j]));
}

function focusLabels(world, { ids, id }) {
  const rank = world.nodes[id].rank;
  const distance = i => Math.abs(world.nodes[i].rank - rank);
  return [id, ...[...ids].filter(i => i !== id).sort((a, b) => distance(a) - distance(b) || a - b)
    .slice(0, 11)].map(i => ({ ...world.nodes[i], layoutIndex: i, text: world.nodes[i].name, top: i === id }));
}

function focusOpacity(amount, target, elapsed, reduced) {
  if (reduced) return target;
  return target ? Math.min(1, amount + elapsed / 120) : Math.max(0, amount - elapsed / 250);
}

const atlasInstanceVertex = `#version 300 es
precision highp float;
layout(location=0) in vec4 aRect;
layout(location=1) in vec2 aTurnAndShape;
layout(location=2) in vec4 aColour;
layout(location=3) in float aLift;
uniform vec2 uSize;
uniform vec4 uTilt; // sin and cos of the pitch, eye distance in CSS pixels, 1 when the map is tilted
out vec2 vCorner;
out vec2 vScreen;
flat out float vShape;
flat out vec4 vColour;
void main() {
  vCorner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
  vShape = aTurnAndShape.y;
  vColour = aColour;
  bool stem = aTurnAndShape.y == 5.0;
  vec2 p = stem ? vec2(vCorner.x * aRect.z, 0.0) : vCorner * aRect.zw;
  float c = cos(aTurnAndShape.x), s = sin(aTurnAndShape.x);
  vec2 xy = aRect.xy + mat2(c, s, -s, c) * p;
  vScreen = xy;
  if (uTilt.w > 0.0) {
    // The flat map lies on a plane tilted back by the pitch; w divides by the depth for perspective.
    vec2 u = xy - 0.5 * uSize;
    float q = max(uTilt.z - u.y * uTilt.x, 0.05 * uTilt.z);
    gl_Position = vec4(vec2(u.x, u.y * uTilt.y) * vec2(2.0, -2.0) / uSize, 0.0, q / uTilt.z);
    gl_Position.y += 2.0 * aLift * (stem ? vCorner.y * 0.5 + 0.5 : 1.0) / uSize.y;
  } else {
    gl_Position = vec4(xy / uSize * vec2(2.0, -2.0) + vec2(-1.0, 1.0), 0.0, 1.0);
  }
}
`;

const atlasInstanceFragment = `#version 300 es
precision highp float;
in vec2 vCorner;
in vec2 vScreen;
flat in float vShape;
flat in vec4 vColour;
uniform vec2 uSize;
uniform vec3 uFog; // distance unit in CSS pixels, fade start, draw distance (0: no fade)
uniform vec4 uTilt;
out vec4 colour;
void main() {
  vec2 p = vCorner;
  float alpha = vColour.a;
  vec3 rgb = vColour.rgb;
  if (vShape == 1.0 || vShape == 4.0) {
    if (dot(p, p) > 1.0) discard;
  } else if (vShape == 2.0) {
    // Statement closure is the land. The proof uses the grey-blue fog gradient.
    bool land = p.y > -0.62 && p.y < 0.75 && abs(p.x) < (p.y + 0.62) * 0.68;
    float fog = (1.0 - smoothstep(0.0, 0.67, length(p - vec2(0.0, -0.53)))) * 0.60;
    if (!land && fog <= 0.0) discard;
    vec3 haze = vec3(0.58, 0.64, 0.70);
    rgb = land ? mix(rgb, haze, fog) : haze;
    alpha = land ? alpha : fog;
  } else if (vShape == 3.0 && abs(p.x) + abs(p.y) > 1.0) discard;
  else if (vShape == 6.0 && dot(p, p) > 1.0) discard;
  if (uFog.z > 0.0 && vShape != 6.0) {
    vec2 u = vScreen - 0.5 * uSize;
    float d;
    if (uTilt.w > 0.0) {
      // Distance from the eye: the near side stays clear, the far side fades towards the horizon.
      vec3 eye = vec3(u.x, u.y * uTilt.y, uTilt.z - u.y * uTilt.x);
      d = 1.0 + max(0.0, length(eye) - uTilt.z) / uFog.x;
    } else {
      vec2 offset = u / uFog.x;
      d = sqrt(1.0 + dot(offset, offset));
    }
    float fade = smoothstep(uFog.y, uFog.z, d);
    alpha *= vShape == 1.0 || vShape == 2.0 ? 1.0 - 0.6 * fade : 1.0 - fade;
    if (alpha <= 0.002) discard;
  }
  colour = vec4(rgb, alpha);
}
`;

export const ATLAS_ISLAND_BUDGET = 64;

export function atlasLift(item, scale, tilt) {
  return (item.lift ?? 0) * scale * tilt.s;
}

class AtlasRenderer {
  constructor(canvas, signal) {
    this.canvas = canvas;
    const gl = this.gl = canvas.getContext("webgl2", { alpha: false, antialias: true, depth: true });
    if (!gl) throw new Error("WebGL2 is required to open the atlas.");
    const allocate = allocator(gl, signal);
    this.program = program(gl, atlasInstanceVertex, atlasInstanceFragment, allocate);
    this.vao = allocate("VertexArray");
    this.buffer = allocate("Buffer");
    this.data = new Float32Array((ATLAS_BUDGET * 2 + ATLAS_POINT_BUDGET + ATLAS_ISLAND_BUDGET) * 11);
    gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, this.data.byteLength, gl.DYNAMIC_DRAW);
    attribute(gl, 0, 4, 11, 0);
    attribute(gl, 1, 2, 11, 4);
    attribute(gl, 2, 4, 11, 6);
    attribute(gl, 3, 1, 11, 10);
  }

  theme() {
    const css = getComputedStyle(document.documentElement);
    this.background = rgba(css.getPropertyValue("--bg").trim());
    this.ink = rgba(css.getPropertyValue("--dim").trim());
  }

  instance(x, y, w, h, turn, shape, colour, alpha, lift = 0) {
    const data = this.data;
    let i = this.offset;
    data[i++] = x;
    data[i++] = y;
    data[i++] = w;
    data[i++] = h;
    data[i++] = turn;
    data[i++] = shape;
    data[i++] = colour[0];
    data[i++] = colour[1];
    data[i++] = colour[2];
    data[i++] = alpha;
    data[i++] = lift;
    this.offset = i;
  }

  draw(frame, width, height, x, y, scale, ratio, range = Infinity, tilt = null) {
    const { gl, canvas, program: p } = this;
    const w = Math.round(width * ratio), h = Math.round(height * ratio);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const tx = width / 2 - x * scale, ty = height / 2 - y * scale;
    const rise = item => tilt ? atlasLift(item, scale, tilt) : 0;
    this.offset = 0;
    for (const island of frame.islands) {
      const radius = island.radius * scale;
      this.instance(island.x * scale + tx, island.y * scale + ty, radius, radius, 0, 6, this.ink, 0.1);
    }
    for (let i = frame.count - 1; i >= 0; i--) {
      const item = frame.items[i];
      if (!item.road) continue;
      this.instance(item.x * scale + tx, item.y * scale + ty, item.length * scale / 2, item.stroke,
        item.angle, 0, this.ink, item.across ? 0.1 : 0.28);
    }
    if (tilt) {
      for (let i = frame.count - 1; i >= 0; i--) {
        const item = frame.items[i];
        if (!item.region || !item.lift) continue;
        this.instance(item.x * scale + tx, item.y * scale + ty, 0.6, 0, 0, 5, this.ink, 0.45, rise(item));
      }
    }
    for (let i = frame.count - 1; i >= 0; i--) {
      const item = frame.items[i];
      if (!item.region) continue;
      const shape = item.region.kind === "statement" ? 2 : 1;
      const radius = Math.max(shape === 2 ? 5 : 2, item.radius * scale);
      this.instance(item.x * scale + tx, item.y * scale + ty, radius, radius, 0, shape,
        item.colour, item.detail && shape === 1 ? 0.24 : 0.92, rise(item));
    }
    for (let i = frame.count - 1; i >= 0; i--) {
      const point = frame.items[i];
      if (point.region || point.road) continue;
      const item = point.owner, size = item.level === 1 ? 4 : 2.2;
      this.instance((item.x + point.x * item.radius * 4) * scale + tx,
        (item.y + point.y * item.radius * 4) * scale + ty, size, size, 0,
        item.level === 1 ? 3 : 4, item.colour, 0.95, rise(item));
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.viewport(0, 0, w, h);
    gl.clearColor(this.background[0], this.background[1], this.background[2], this.background[3]);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(p.result);
    gl.uniform2f(p.uniforms.uSize, width, height);
    const end = range * ATLAS_FOG_SCALE;
    const unit = tilt ? 0.3 * tilt.eye : 0.4 * Math.min(width, height);
    if (end < Infinity) gl.uniform3f(p.uniforms.uFog, unit, FOG_START * end, end);
    else gl.uniform3f(p.uniforms.uFog, 0, 0, 0);
    if (tilt) gl.uniform4f(p.uniforms.uTilt, tilt.s, tilt.c, tilt.eye, 1);
    else gl.uniform4f(p.uniforms.uTilt, 0, 0, 0, 0);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.data, 0, this.offset);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.offset / 11);
  }
}

export function showAtlas(root, canvas, atlas, { signal, openWorld, settings, getHref, legacy }) {
  const $ = id => root.querySelector("#" + id);
  const renderer = new AtlasRenderer(canvas, signal);
  const grouped = Boolean(atlas.islands);
  const frame = new AtlasFrame(atlas, ATLAS_BUDGET, ATLAS_POINT_BUDGET, grouped ? atlasRegionsOf(settings) : null);
  frame.showRoads(grouped ? atlasRoadsOf(settings) : "all");
  for (const item of frame.regions) item.colour = rgba(item.region.colour);
  root.querySelector(".toolbar").hidden = true;
  for (const id of ["info", "shape-key", "road-key", "status", "gates-toggle", "info-toggle"]) $(id).hidden = true;
  const showLegend = open => {
    $("legend-block").hidden = !open;
    $("legend-toggle").setAttribute("aria-pressed", open);
  };
  showLegend(settings.legend !== false);
  $("legend-toggle").onclick = () => {
    const open = $("legend-block").hidden;
    showLegend(open);
    settings.legend = open;
    if (!legacy) saveSetting("legend", open);
  };
  const screen = $("atlas-screen"), map = $("atlas-map"), details = $("atlas-details");
  screen.hidden = false;
  $("title").textContent = "Atlas of worlds";
  $("legend").textContent = "Disc size shows closure size. Colour shows the dominant area. Roads show computed gateways. Fog marks statement proofs.";

  const controls = document.createElement("div"), form = $("place-search");
  const field = form.querySelector("input");
  field.placeholder = "Find a world";
  field.setAttribute("aria-label", "Find a world");
  form.querySelector("ul").setAttribute("aria-label", "Worlds");
  form.querySelector("output").textContent = "No matching worlds.";
  controls.style.display = "flex";
  controls.style.gap = "0.5em";
  controls.style.flexWrap = "wrap";
  const enter = document.createElement("button"), overview = document.createElement("button");
  enter.textContent = "Enter world";
  enter.hidden = true;
  overview.textContent = "Overview";
  const zoomIn = document.createElement("button"), zoomOut = document.createElement("button");
  zoomIn.textContent = "+";
  zoomOut.textContent = "−";
  zoomIn.setAttribute("aria-label", "Zoom in");
  zoomOut.setAttribute("aria-label", "Zoom out");
  zoomIn.onclick = () => zoom(1.35, width / 2, height / 2);
  zoomOut.onclick = () => zoom(1 / 1.35, width / 2, height / 2);
  const unpositioned = document.createElement("select");
  unpositioned.setAttribute("aria-label", "Worlds without mapped places");
  unpositioned.style.maxWidth = "100%";
  unpositioned.append(new Option("Worlds without mapped places", ""));
  for (const region of atlas.catalogue) {
    if (!region.position) unpositioned.append(new Option(region.title, region.id));
  }
  unpositioned.onchange = () => {
    const region = atlas.regions.get(unpositioned.value);
    unpositioned.selectedIndex = 0;
    if (region) selectRegion(region);
  };
  let range = drawRange(drawDistanceOf(settings));
  const distance = drawDistanceControl(settings, !legacy, next => {
    range = next;
    redraw();
  });
  const remember = (name, value) => {
    settings[name] = value;
    if (!legacy) saveSetting(name, value);
  };
  const regionsChoice = document.createElement("select"), roadsChoice = document.createElement("select");
  regionsChoice.setAttribute("aria-label", "Regions");
  roadsChoice.setAttribute("aria-label", "Roads per world");
  for (const [key, grouping] of atlas.islands ?? []) regionsChoice.append(new Option(`Regions: ${grouping.label}`, key));
  for (const value of ATLAS_ROADS) {
    roadsChoice.append(new Option(value === "all" ? "Roads: all" : value === 0 ? "Roads: selected world only" :
      `Roads: ${value} per world`, String(value)));
  }
  regionsChoice.hidden = roadsChoice.hidden = !grouped;
  if (grouped) {
    regionsChoice.value = atlasRegionsOf(settings);
    roadsChoice.value = String(atlasRoadsOf(settings));
  }
  const describeAtlas = () => facts.describe("Atlas of worlds", atlasFacts(atlas, [...compassColours.keys()],
    { grouping: frame.grouping, roads: grouped ? atlasRoadsOf(settings) : "all" }));
  regionsChoice.onchange = () => {
    remember("atlasRegions", regionsChoice.value);
    frame.arrange(regionsChoice.value);
    describeAtlas();
    if (width && height) {
      fit = Math.min(width / frame.mapWidth, height / frame.mapHeight) * (tilt ? 1.45 : 1);
      reset();
    }
  };
  roadsChoice.onchange = () => {
    const value = roadsChoice.value === "all" ? "all" : Number(roadsChoice.value);
    remember("atlasRoads", value);
    frame.showRoads(value);
    describeAtlas();
    redraw();
  };
  // 3D: the map tilts back towards a horizon; the draw distance then fades its far side.
  let tilted = settings.atlas3d !== false, tilt = null;
  const view3d = document.createElement("button");
  view3d.className = "atlas-view-toggle";
  view3d.textContent = "3D";
  view3d.title = "Tilt the map towards the horizon (V)";
  view3d.setAttribute("aria-keyshortcuts", "V");
  const updateTilt = () => { tilt = tilted && width && height ? atlasTilt(width, height) : null; };
  function show3d(on) {
    tilted = on;
    view3d.setAttribute("aria-pressed", on);
    distance.hidden = !on;
    updateTilt();
    if (width && height) refit();
    redraw();
  }
  // The overview fits the whole map; the tilted map is foreshortened, so it may come closer.
  function refit() {
    const next = Math.min(width / frame.mapWidth, height / frame.mapHeight) * (tilt ? 1.45 : 1);
    settle();
    scale *= next / fit;
    zoomGoal = scale;
    fit = next;
  }
  view3d.onclick = () => {
    show3d(!tilted);
    settings.atlas3d = tilted;
    if (!legacy) saveSetting("atlas3d", tilted);
  };
  // Map facts on the atlas: its toggle stands beside 3D (the atlas has no View menu); the block sits on the map.
  const facts = mapFacts(root, settings, remember, "More: What the atlas shows, beside the map", () => {
    const about = $("atlas-about");
    about.scrollIntoView?.({ block: "nearest" });
    about.tabIndex = -1;
    about.focus({ preventScroll: true });
  }, signal, grouped);
  describeAtlas();
  map.append($("map-facts"));
  controls.append(form, enter, zoomIn, zoomOut, overview, view3d, $("facts-toggle"), regionsChoice, roadsChoice,
    unpositioned, distance);
  screen.prepend(controls);
  // Its frame rate: frames drawn per second, refreshed twice a second. The atlas draws only while something moves.
  let drawn = 0, counted = performance.now();
  const rate = setInterval(() => {
    const now = performance.now();
    if (facts.shown) facts.rate(drawn * 1000 / (now - counted));
    drawn = 0;
    counted = now;
  }, 500);
  signal.addEventListener("abort", () => clearInterval(rate), { once: true });
  const loading = document.createElement("div");
  loading.setAttribute("role", "status");
  loading.style.minHeight = "1.45em";
  controls.after(loading);
  canvas.removeAttribute("aria-hidden");
  canvas.setAttribute("aria-label", "Atlas map. Arrow keys pan. Plus and minus zoom. Enter opens the selected world.");
  canvas.tabIndex = 0;
  canvas.style.touchAction = "none";
  canvas.style.cursor = "grab";

  // The guided lesson points to the existing IVT–Reciprocity road with a DOM control.
  const guided = new URL(getHref()).searchParams.has("lesson") &&
    frame.roads.find(({ road }) => road.a === "ivt" && road.b === "reciprocity");
  const roadTarget = guided && atlasRoadButton(atlas, guided.road, inspectRoad);
  if (roadTarget) {
    Object.assign(roadTarget.style, { width: "28px", height: "20px", transform: "translate(-50%, -50%)",
      transformOrigin: "center", border: "1px solid var(--accent)", borderRadius: "4px" });
    map.append(roadTarget);
  }

  let width = 0, height = 0, scale = 1, fit = 1, request = 0;
  let x = frame.centerX, y = frame.centerY, selected, pointed, pending;
  let dragging = false, moved = false, pressX = 0, pressY = 0;
  const previews = new Map(), failed = new Set();
  const lastNearby = Array(frame.nearby.length).fill(null);
  let previewFailure;
  // Eased camera: a zoom keeps its anchor (world x, y, screen x, y) still; key pans and drag throws glide.
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const smooth = () => !settings.reducedMotion && !motion.matches;
  let zoomGoal = 1, anchor = null, pan = [0, 0], velocity = [0, 0], last = 0, trace = [];
  const names = document.createElement("div"), nameEntries = new Map();
  names.className = "atlas-labels";
  names.setAttribute("aria-hidden", "true");
  canvas.after(names);
  let nameGeneration = 0;

  function redraw() {
    if (!request) request = requestAnimationFrame(draw);
  }

  function settle() {
    anchor = null;
    pan = [0, 0];
    velocity = [0, 0];
    zoomGoal = scale;
  }

  function shift(dx, dy) {
    x += dx / scale;
    y += dy / scale;
    if (anchor) {
      anchor[0] += dx / scale;
      anchor[1] += dy / scale;
    }
  }

  function animate(now) {
    const dt = last ? Math.min(0.1, Math.max(0, (now - last) / 1000)) : 1 / 60;
    const eased = smooth(), active = [];
    if (anchor) {
      const ratio = zoomGoal / scale;
      scale = !eased || Math.abs(ratio - 1) < 1e-3 ? zoomGoal : scale * ratio ** (1 - Math.exp(-12 * dt));
      x = anchor[0] - (anchor[2] - width / 2) / scale;
      y = anchor[1] - (anchor[3] - height / 2) / scale;
      if (scale === zoomGoal) anchor = null;
      else active.push("zoom");
    }
    if (pan[0] || pan[1]) {
      const f = eased ? 1 - Math.exp(-10 * dt) : 1;
      const part = pan.map(v => Math.abs(v) < 0.5 ? v : v * f);
      pan = pan.map((v, i) => v - part[i]);
      shift(part[0], part[1]);
      if (pan[0] || pan[1]) active.push("pan");
    }
    if (velocity[0] || velocity[1]) {
      shift(-velocity[0] * dt, -velocity[1] * dt);
      const decay = Math.exp(-5 * dt);
      velocity = Math.hypot(...velocity) * decay < 20 ? [0, 0] : velocity.map(v => v * decay);
      active.push("throw");
    }
    last = active.length ? now : 0;
    return active.length > 0;
  }

  // Flat map positions (CSS pixels, as the 2D map draws them) to the screen and back, through the tilt when on.
  function toScreen(fx, fy) {
    if (!tilt) return [fx, fy, 1];
    const point = tilt.project(fx - width / 2, fy - height / 2);
    return point && [point[0] + width / 2, point[1] + height / 2, point[2]];
  }
  function toFlat(sx, sy) {
    if (!tilt) return [sx, sy];
    const point = tilt.unproject(sx - width / 2, sy - height / 2);
    return point && [point[0] + width / 2, point[1] + height / 2];
  }

  function fogAt(px, py) {
    return tilt ? atlasTiltFog(px - width / 2, py - height / 2, tilt, range) : 0;
  }

  function discAt(item) {
    const at = toScreen(width / 2 + (item.x - x) * scale, height / 2 + (item.y - y) * scale);
    return at && [at[0], at[1] - (tilt ? atlasLift(item, scale, tilt) * at[2] : 0), at[2]];
  }

  // Region names grow as the map comes closer and fade with the draw distance.
  // Larger regions (and the selected one) claim their place first; overlapping names give way.
  function placeNames() {
    const generation = ++nameGeneration, base = 24, gap = 4;
    const size = Math.min(base, Math.max(10, 11 * (scale / fit) ** 0.45));
    const candidates = [];
    for (let i = 0; i < frame.count; i++) if (frame.items[i].region) candidates.push(frame.items[i]);
    candidates.sort((a, b) => (b.region === selected) - (a.region === selected) ||
      b.region.places - a.region.places || (a.region.id < b.region.id ? -1 : 1));
    const boxes = [];
    for (const island of frame.islands) {
      const key = "island:" + island.island.id;
      let entry = nameEntries.get(key);
      if (!entry) {
        const element = document.createElement("span");
        element.className = "atlas-island-name";
        element.textContent = island.island.label;
        names.append(element);
        entry = { element, width: element.offsetWidth, height: element.offsetHeight, shown: 0, style: "" };
        nameEntries.set(key, entry);
      }
      const at = toScreen(width / 2 + (island.x - x) * scale, height / 2 + (island.y - island.radius - y) * scale);
      if (!at) continue;
      const s = Math.min(1.2, Math.max(0.7, at[2])), w = entry.width * s, h = entry.height * s;
      const left = at[0] - w / 2, top = at[1] - h;
      if (top > height || top + h < 0 || left > width || left + w < 0) continue;
      if (boxes.some(box => left < box[0] + box[2] + gap && box[0] < left + w + gap &&
          top < box[1] + box[3] + gap && box[1] < top + h + gap)) continue;
      boxes.push([left, top, w, h]);
      entry.shown = generation;
      const style = `${left.toFixed(1)},${top.toFixed(1)},${s.toFixed(3)}`;
      if (style !== entry.style) {
        entry.style = style;
        entry.element.style.transform = `translate(${left.toFixed(1)}px,${top.toFixed(1)}px) scale(${s.toFixed(3)})`;
      }
      if (entry.element.style.visibility) entry.element.style.visibility = "";
    }
    for (const item of candidates) {
      if (boxes.length >= 60) break;
      const sx = width / 2 + (item.x - x) * scale, sy = height / 2 + (item.y - y) * scale;
      const fade = fogAt(sx, sy);
      if (fade >= 0.98) continue;
      let entry = nameEntries.get(item.region.id);
      if (!entry) {
        const element = document.createElement("span");
        element.textContent = item.region.label;
        names.append(element);
        entry = { element, width: element.offsetWidth, height: element.offsetHeight, shown: 0, style: "" };
        nameEntries.set(item.region.id, entry);
      }
      const radius = Math.max(item.region.kind === "statement" ? 5 : 2, item.radius * scale);
      // In 3D a name also grows with its nearness on the tilted map.
      const at = toScreen(sx, sy + radius + 1);
      if (!at) continue;
      if (tilt) at[1] -= atlasLift(item, scale, tilt) * at[2];
      const s = Math.min(1.15, size / base * at[2]), w = entry.width * s, h = entry.height * s;
      const left = Math.max(2, Math.min(width - w - 2, at[0] - w / 2)), top = at[1];
      if (top > height || top + h < 0 || at[0] < 0 || at[0] > width) continue;
      if (boxes.some(box => left < box[0] + box[2] + gap && box[0] < left + w + gap &&
          top < box[1] + box[3] + gap && box[1] < top + h + gap)) continue;
      boxes.push([left, top, w, h]);
      entry.shown = generation;
      const opacity = Math.round((1 - fade) * 20) / 20;
      const style = `${left.toFixed(1)},${top.toFixed(1)},${s.toFixed(3)},${opacity}`;
      if (style !== entry.style) {
        entry.style = style;
        entry.element.style.transform = `translate(${left.toFixed(1)}px,${top.toFixed(1)}px) scale(${s.toFixed(3)})`;
        entry.element.style.opacity = opacity === 1 ? "" : String(opacity);
      }
      if (entry.element.style.visibility) entry.element.style.visibility = "";
    }
    for (const entry of nameEntries.values()) {
      if (entry.shown !== generation && !entry.element.style.visibility) entry.element.style.visibility = "hidden";
    }
  }

  function draw(now = performance.now()) {
    request = 0;
    if (!width || !height) return;
    if (animate(now)) redraw();
    frame.update(width, height, x, y, scale, previews, selected?.id, tilt && [tilt.width, tilt.height]);
    renderer.draw(frame, width, height, x, y, scale, pixelRatio(settings), tilt ? range : Infinity, tilt);
    drawn++;
    placeNames();
    if (roadTarget) {
      roadTarget.hidden = !frame.items.includes(guided);
      const at = !roadTarget.hidden && toScreen(width / 2 + (guided.x - x) * scale, height / 2 + (guided.y - y) * scale);
      if (at) {
        roadTarget.style.left = `${at[0]}px`;
        roadTarget.style.top = `${at[1]}px`;
      }
    }
    for (let i = 0; i < frame.nearby.length; i++) {
      const item = frame.nearby[i];
      if (item && !lastNearby.includes(item)) atlas.cache.touch(item.region.id);
    }
    for (let i = 0; i < lastNearby.length; i++) lastNearby[i] = frame.nearby[i];
    if (pending) return;
    if (previewFailure && !frame.nearby.includes(previewFailure)) {
      previewFailure = null;
      loading.textContent = "";
    }
    for (const item of frame.nearby) {
      if (item && !previews.has(item.region.id) && !failed.has(item.region.id)) {
        void loadPreview(item);
        return;
      }
    }
  }

  async function loadPreview(item) {
    const { id, label } = item.region;
    pending = true;
    loading.textContent = `Loading ${label}…`;
    try {
      const scene = await atlas.cache.get(id);
      if (signal.aborted) return;
      const preview = atlasImpostors(scene);
      for (const point of preview.districts) point.owner = item;
      for (const point of preview.places) point.owner = item;
      previews.set(id, preview);
      for (const cachedId of previews.keys()) {
        if (!atlas.cache.peek(cachedId)) previews.delete(cachedId);
      }
      loading.textContent = "";
    } catch (error) {
      if (signal.aborted) return;
      failed.add(id);
      previewFailure = item;
      loading.textContent = error?.missingWorld ? `${label}: this world's page is not built in this copy.` :
        `${label} scene unavailable. Enter world to retry.`;
    } finally {
      pending = false;
      if (!signal.aborted) redraw();
    }
  }

  function selectRegion(region, focus = false) {
    selected = region;
    pointed = null;
    enter.hidden = !region?.source;
    details.textContent = !region ? "Select a region or road. Scroll to zoom and drag to pan." :
      !region.position ? `${region.label} · No mapped places in this catalogue.` :
      `${region.label} · ${region.area.replace(/^Mathlib\./, "")} · ${region.places.toLocaleString()} places` +
        (region.statement ? " · Statement closure, with its proof in fog." : "");
    if (focus && region?.position) {
      const item = frame.byId.get(region.id);
      settle();
      x = item.x;
      y = item.y;
      scale = zoomGoal = Math.max(fit, Math.min(width, height) * 0.008);
      failed.delete(region.id);
      redraw();
    }
  }

  function openSelected() {
    if (selected?.source) openWorld(selected.id);
  }

  function reset() {
    settle();
    x = frame.centerX;
    y = frame.centerY;
    scale = zoomGoal = fit;
    selectRegion(null);
    redraw();
  }

  function zoom(factor, sx, sy) {
    const [px, py] = toFlat(sx, sy) ?? [width / 2, height / 2];
    zoomGoal = Math.max(fit * 0.75, Math.min(fit * 48, (anchor ? zoomGoal : scale) * factor));
    anchor = [x + (px - width / 2) / scale, y + (py - height / 2) / scale, px, py];
    velocity = [0, 0];
    redraw();
  }

  function hit(event) {
    const rect = canvas.getBoundingClientRect();
    const sx = event.clientX - rect.left, sy = event.clientY - rect.top, flat = toFlat(sx, sy);
    const roadsHere = flat && fogAt(flat[0], flat[1]) < 0.98;
    const px = flat && (flat[0] - width / 2) / scale + x;
    const py = flat && (flat[1] - height / 2) / scale + y;
    let road, roadDistance = (5 / scale) ** 2, region, nearest = Infinity;
    for (let i = 0; i < frame.count; i++) {
      const item = frame.items[i];
      if (item.region) {
        const at = discAt(item);
        if (!at) continue;
        const distance = (sx - at[0]) ** 2 + (sy - at[1]) ** 2;
        if (distance < nearest && distance <= Math.max(item.radius * scale * at[2], 6) ** 2) {
          nearest = distance;
          region = item.region;
        }
      } else if (item.road && roadsHere) {
        const distance = atlasRoadDistance(item.from.x - px, item.from.y - py, item.to.x - px, item.to.y - py);
        if (distance < roadDistance) {
          roadDistance = distance;
          road = item.road;
        }
      }
    }
    if (region) selectRegion(region);
    else if (road && road !== pointed) inspectRoad(road);
    else if (!road) selectRegion(null);
  }

  function inspectRoad(road, description) {
    selected = null;
    enter.hidden = true;
    pointed = road;
    details.textContent = description ?? atlasRoadDescription(atlas, road);
  }

  wireSearch(form, title => title.trim() ? searchWorlds(atlas, title).map(region => ({ name: region.title })) : [],
    title => selectRegion(atlas.catalogue.find(region => region.title === title), true));
  enter.onclick = openSelected;
  overview.onclick = reset;
  canvas.addEventListener("wheel", event => {
    event.preventDefault();
    zoom(Math.exp(-Math.max(-120, Math.min(120, event.deltaY)) * 0.004), event.offsetX, event.offsetY);
  }, { passive: false, signal });
  canvas.addEventListener("pointerdown", event => {
    if (event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    dragging = true;
    moved = false;
    velocity = [0, 0];
    pressX = event.clientX;
    pressY = event.clientY;
    trace = [[event.timeStamp, pressX, pressY]];
  }, { signal });
  canvas.addEventListener("pointermove", event => {
    if (!dragging) return;
    const dx = event.clientX - pressX, dy = event.clientY - pressY;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    moved = true;
    // On the tilted map, the point under the pointer stays under it.
    const rect = canvas.getBoundingClientRect();
    const from = toFlat(pressX - rect.left, pressY - rect.top), to = toFlat(event.clientX - rect.left, event.clientY - rect.top);
    if (from && to) shift(from[0] - to[0], from[1] - to[1]);
    else shift(-dx, -dy);
    pressX = event.clientX;
    pressY = event.clientY;
    trace.push([event.timeStamp, pressX, pressY]);
    while (trace.length > 2 && event.timeStamp - trace[0][0] > 100) trace.shift();
    redraw();
  }, { signal });
  canvas.addEventListener("pointerup", event => {
    if (dragging && !moved) hit(event);
    // A quick drag keeps the map gliding for a moment.
    if (dragging && moved && smooth() && trace.length > 1) {
      const [t0, x0, y0] = trace[0], [t1, x1, y1] = trace.at(-1), span = (t1 - t0) / 1000;
      if (span > 0.008 && event.timeStamp - t1 < 60) {
        velocity = [(x1 - x0) / span, (y1 - y0) / span];
        const speed = Math.hypot(...velocity), limit = 3000;
        if (speed > limit) velocity = velocity.map(v => v * limit / speed);
        redraw();
      }
    }
    trace = [];
    dragging = false;
  }, { signal });
  canvas.addEventListener("lostpointercapture", () => { dragging = false; }, { signal });
  canvas.addEventListener("dblclick", () => { if (!moved && !pointed) openSelected(); }, { signal });
  canvas.addEventListener("keydown", event => {
    const step = 50; // CSS pixels, eased
    switch (event.key) {
      case "ArrowLeft": pan[0] -= step; break;
      case "ArrowRight": pan[0] += step; break;
      case "ArrowUp": pan[1] -= step; break;
      case "ArrowDown": pan[1] += step; break;
      case "+": case "=": zoom(1.35, width / 2, height / 2); break;
      case "-": zoom(1 / 1.35, width / 2, height / 2); break;
      case "Enter": openSelected(); break;
      case "Home": reset(); break;
      case "v": case "V": view3d.click(); break;
      default: return;
    }
    event.preventDefault();
    redraw();
  }, { signal });
  const observer = new ResizeObserver(() => {
    width = map.clientWidth;
    height = map.clientHeight;
    if (!width || !height) return;
    updateTilt();
    refit();
    redraw();
  });
  observer.observe(map);
  signal.addEventListener("abort", () => {
    observer.disconnect();
    cancelAnimationFrame(request);
  }, { once: true });
  const theme = () => { renderer.theme(); redraw(); };
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", theme, { signal });
  const themeObserver = new MutationObserver(theme);
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  signal.addEventListener("abort", () => themeObserver.disconnect(), { once: true });
  view3d.setAttribute("aria-pressed", tilted);
  distance.hidden = !tilted;
  selectRegion(null);
  theme();
}

// A slider over the same named steps as the Settings screen; both write settings.drawDistance.
function drawDistanceControl(settings, persist, change) {
  const label = document.createElement("label"), input = document.createElement("input");
  const output = document.createElement("output");
  label.className = "draw-distance";
  label.title = "How far you see before places, roads and names fade into the background";
  input.type = "range";
  input.setAttribute("aria-label", "Draw distance");
  input.min = "0";
  input.max = String(DRAW_DISTANCES.length - 1);
  input.step = "1";
  const show = () => {
    const name = drawDistanceOf(settings);
    input.value = String(DRAW_DISTANCES.indexOf(name));
    input.setAttribute("aria-valuetext", name);
    output.textContent = name;
  };
  input.oninput = () => {
    settings.drawDistance = DRAW_DISTANCES[Number(input.value)];
    show();
    change(drawRange(settings.drawDistance));
  };
  input.onchange = () => { if (persist) saveSetting("drawDistance", settings.drawDistance); };
  show();
  label.append("Draw distance ", input, " ", output);
  return label;
}

function pixelRatio(settings) {
  return Math.min(devicePixelRatio || 1, settings.quality === "1x" ? 1 : MAX_PIXEL_RATIO);
}

export async function start(root, canvas, { embedded, address, atlas, signal, getHref, history, openWorld,
  reload, settings, encounterHref, legacy }) {
  const $ = id => root.querySelector("#" + id);
  const { params } = address;
  let source = address.source;
  const region = atlas?.regions.get(source);
  const atlasSource = region?.source;
  if (region && !atlasSource) throw new Error("This catalogue world has no mapped places.");
  const customScene = source && !atlasSource && !Object.hasOwn(referenceScenes, source);
  const sceneSource = customScene && !legacy ? new URL(source, getHref()).href : source;
  let scene = atlasSource && atlas.cache ? await atlas.cache.get(source) : await loadScene(sceneSource, embedded, atlasSource);
  if (signal.aborted) return;
  let worldId = atlas && sceneWorld(atlas, source, scene, embedded);
  const kinds = new Map();
  let world = new World(gatewayScene(scene, worldId, atlas, kinds));
  let { style, nodes } = world;
  const initialRaid = params.get("raid");
  const raidData = initialRaid === null ? null : await loadRaid(initialRaid, getHref());
  let raid = raidData === null ? null : buildRaid(raidData, world);
  let trail = history.state?.atlasTrail;
  if (!Array.isArray(trail) || !trail.every(entry => atlas?.regions.has(entry.world)) ||
      trail.at(-1)?.world !== worldId) trail = worldId ? [{ world: worldId }] : [];
  if (signal.aborted) return;
  const status = $("status"), places = $("places");
  const renderer = new Renderer(canvas, world, raid, signal), simulation = new Simulation(style);
  let navigation, search, transition, preparedOptions, preparing = false;
  const destinations = document.createElement("select");
  destinations.setAttribute("aria-label", "Travel through a gateway");
  $("world-trail").after(destinations);
  destinations.onchange = () => {
    const id = destinations.value;
    destinations.selectedIndex = 0;
    if (id) void travel(Number(id));
  };
  const profile = params.has("profile") ?
    new FrameProfile(renderer.gl, $("profile"), $("profile-summary")) : null;
  let measuring = null;
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const reduced = { get matches() { return settings.reducedMotion || motion.matches; } };
  const layout = renderer.layout;
  renderer.switchLayout(layoutFor(world, params.get("layout")), performance.now(), true);
  renderer.colourMode = colourFor(world, params.get("colour"));
  let cameraTarget = -1, layoutTarget = -1;
  let flow = !reduced.matches, hover = -1, selection = null, dirty = true, pointer = null;
  let lastView, pickDirty = false, labels = [], labelsDirty = true, flight = null;
  let activeCompass, compassLabels = [];
  let activeFocus = null, focusSelection = null, hoverReady = Infinity, depth = 1;
  let preview, pointedRoad, focusedRoad, realmLabels = [];
  const depthButtons = [...$("depth").querySelectorAll("button")];
  let fullSelection = -1, hoverFull = -1, fullWatch = null;
  simulation.smooth = !reduced.matches;
  let drawDistance = drawRange(drawDistanceOf(settings));
  simulation.drawRange = drawDistance;
  const viewOf = camera => {
    const view = projection(camera, canvas.clientWidth, canvas.clientHeight);
    view.drawDistance = drawDistance;
    return view;
  };
  const cssView = () => viewOf(simulation.sample().camera);
  $("flow").after(drawDistanceControl(settings, !legacy, range => {
    drawDistance = range;
    simulation.drawRange = range;
    simulation.zoom(simulation.goal.zoom);   // a nearer draw distance pulls a far camera back in
    dirty = pickDirty = labelsDirty = true;
  }));
  const pressed = (id, value) => $(id).setAttribute("aria-pressed", value);
  let facts = null;
  function updateFacts() {
    if (!facts) return;
    const region = atlas?.regions.get(worldId), why = $("explanation").querySelector(".why b")?.textContent;
    facts.link(why ? `${why.replace(/:$/, "")}: open Key` : "Why it looks like this: open Key");
    // The world's name as the trail and the atlas give it; a scene's own title only for a world the atlas does not
    // know (the FLT scene's title is the Reciprocity world's, world/reciprocity.py scene3d).
    facts.describe(region?.label || style.title || scene.root, worldFacts(world, { mode: layout.mode, colourMode: renderer.colourMode,
      full: renderer.full?.world === worldId ? renderer.full : null, raid: Boolean(raid) }));
  }
  function describeLegend() {
    const { colourMode } = renderer;
    const legend = colourMode === "district" ?
      [...(style.legend || Object.entries(NODE_COLOURS).slice(0, 4).map(([k, c]) => [k, c, k]))] :
      foundationLegend(world.composition, colourMode, renderer.background[0] < 0.5);
    if (raid) legend.push(["scaffold", SCAFFOLD, "open quest"],
      ["assumed", DIM_STONE, "resting on an open quest, or unchecked"], ["raid-path", "#E8B85C", "raid critical path"]);
    if (world.fogMarks.some(mark => mark.density)) legend.push(["proof-fog", "",
      atlas?.regions.get(worldId)?.statement ? "fog: statement proof at this Mathlib pin" : "fog: not proved in Lean yet (sorry)"]);
    if (world.fogMarks.some(mark => mark.dashed)) legend.push(["proof-dashed", "", "dashed: proved assuming the fogged places"]);
    $("legend").replaceChildren(...legend.filter(([, , word]) => word).map(([kind, colour, word]) => {
      const item = document.createElement("span"), chip = document.createElement("i");
      chip.className = "dot";
      if (colour) chip.style.backgroundColor = colour;
      else chip.classList.add(kind);
      item.append(chip, word);
      return item;
    }));
    if (world.composition?.worldSummary) {
      const summary = document.createElement("span");
      summary.className = "world-foundations";
      summary.textContent = world.composition.worldSummary;
      $("legend").append(summary);
    }
    $("colour").disabled = !world.composition;
    $("colour-control").title = world.composition ? "Colour the places by district, foundation size or dominant area" :
      "This world's file has no foundation composition, so places are coloured by district only.";
    $("colour").value = colourMode;
    updateFacts();
  }
  function describeWorld() {
    $("title").innerHTML = style.title ? `<strong>${esc(style.title)}</strong> <span class="dim">${esc(style.subtitle || "")}</span>` :
      `<strong>▲ ${esc(scene.root)}</strong> <span class="dim">: ${esc(scene.places)} places . Hasse b1 = ${esc(scene.b1)} . μ = ${esc(scene.mu)}</span>`;
    describeLegend();
    $("gate-key").hidden = !atlas?.gates.has(worldId);
    const byDestination = new Map();
    nodes.forEach(({ gateway }, id) => {
      if (!gateway) return;
      const prior = byDestination.get(gateway.to);
      if (!prior || gateway.rank > prior.gateway.rank) byDestination.set(gateway.to, { id, gateway });
    });
    destinations.replaceChildren(new Option("Travel to…", ""), ...[...byDestination.values()]
      .sort((a, b) => a.gateway.destination.localeCompare(b.gateway.destination))
      .map(({ id, gateway }) => new Option(gateway.destination, id)));
    destinations.hidden = !byDestination.size;
    showLayout();
    describeMetrics();
    void describeAnatomy();
    $("gates-toggle").hidden = !byDestination.size;
    $("gate-key").hidden ||= renderer.showGates === false;
    const path = $("world-path");
    path.replaceChildren();
    for (const entry of trail.slice(0, -1)) path.append(" › " + atlas.regions.get(entry.world).label);
    if (worldId) {
      const current = document.createElement("span");
      current.textContent = atlas.regions.get(worldId).label;
      current.setAttribute("aria-current", "page");
      path.append(" › ", current);
    }
  }
  // Graph measures of this world, each with what it means.
  function describeMetrics() {
    let top = 0, gates = 0, shown = 0;
    for (const n of nodes) {
      if (n.gateway) gates++;
      else top = Math.max(top, n.rank || 0);
      if (isFactPlace(n)) shown++;
    }
    // Places as Map facts counts them: not the hidden district anchors of a ring world (scene.places counts them).
    const rows = [
      ["Top place", scene.root, "the result this world is built around"],
      ["Places", shown, "declarations in this world"],
      ["Highest rank", top, "length of the longest chain down to the ground"],
      ["Roads", world.roads.length, "direct uses between places"],
      ["Gateways", gates, "shared declarations that lead to other worlds"],
      ["Hasse b1", scene.b1, "independent cycles of the cover graph"],
      ["μ", scene.mu, "Möbius function of the order, bottom to top"],
      ["Layouts", [...world.layouts.keys()].map(name => LAYOUT_NAMES.get(name) || name).join(", "), null],
    ].filter(([, value]) => value !== undefined && value !== null && value !== "");
    $("world-metrics").replaceChildren(...rows.flatMap(([name, value, meaning]) => {
      const term = document.createElement("dt"), detail = document.createElement("dd");
      term.textContent = name;
      detail.textContent = typeof value === "number" ? value.toLocaleString("en") : String(value);
      if (meaning) {
        const note = document.createElement("span");
        note.className = "dim";
        note.textContent = " · " + meaning;
        detail.append(note);
      }
      return [term, detail];
    }));
  }
  let anatomyRequest = 0, worldAnatomy = null;
  async function describeAnatomy() {
    const request = ++anatomyRequest, body = $("anatomy-body");
    worldAnatomy = null;
    body.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "dim";
    loading.textContent = "Loading the proof anatomy…";
    body.append(loading);
    const exact = await loadWorldAnatomy(worldId);
    if (signal.aborted || request !== anatomyRequest) return;
    const data = exact ?? mapAnatomy(world);
    worldAnatomy = { data, exact: Boolean(exact), note: anatomyNote(exact, exact ? "world" : "map") };
    body.replaceChildren(anatomyView(document, data, worldAnatomy.note));
  }
  function placeAnatomy(id) {
    const exact = worldAnatomy?.exact && worldAnatomy.data.tops.length === 1 && worldAnatomy.data.tops[0] === nodes[id].name;
    return exact ? worldAnatomy : { data: mapAnatomy(world, [id]), note: anatomyNote(null, "map") };
  }
  function anatomyCard(box, id) {
    const details = box.querySelector(".anatomy-card");
    if (!details) return;
    details.addEventListener("toggle", () => {
      if (!details.open || details.dataset.done) return;
      details.dataset.done = "1";
      const { data, note } = placeAnatomy(id);
      details.append(anatomyView(document, data, note));
    });
  }
  $("info-anatomy").anatomyLines = place => {
    if (!place) return worldAnatomy ? anatomyLines(worldAnatomy.data, worldAnatomy.note) :
      ["The proof anatomy is still loading. Try again in a moment."];
    const id = nodes.findIndex(node => node.name === place && !node.gateway);
    if (id < 0) return [`${place}: ${UNKNOWN_PLACE}.`];
    const { data, note } = placeAnatomy(id);
    return anatomyLines(data, note);
  };
  const roadKeys = $("road-key").querySelectorAll("i");
  function updateRoadKey() {
    ["down", "up", "chain"].forEach((direction, i) => {
      roadKeys[i].style.color = FOCUS_ROADS[direction][renderer.background[0] < 0.5 ? 1 : 0];
    });
  }
  updateRoadKey();
  function showLayout() {
    const single = world.layouts.size === 1;
    $("layout").disabled = single;
    $("layout-control").title = single ?
      "This world's file has only the rank layout. The other layouts are computed when a world is built with them." :
      "Arrange the same places another way. Height stays the rank.";
    $("layout").replaceChildren(...[...world.layouts.keys()].map(name => new Option(LAYOUT_NAMES.get(name) || name, name)));
    const compass = world.compassFor(layout.mode);
    if (compass !== activeCompass) {
      activeCompass = compass;
      compassLabels = (compass?.labels ?? []).map(labelEntry);
      $("compass-labels").replaceChildren(...compassLabels.map(({ element }) => element));
      labelsDirty = true;
    }
    $("layout").value = layout.mode;
    // A world's own "Why …:" line (rh: "Why a ring") gets its lead-in in bold; Map facts links straight to it.
    $("explanation").innerHTML = layoutInfo(world, layout.mode).map(t => {
      const why = t.match(/^(Why [^:]{1,40}):\s/);
      return why ? `<p class="why"><b>${esc(why[1])}:</b> ${esc(t.slice(why[0].length))}</p>` : `<p>${esc(t)}</p>`;
    }).join("");
    updateFacts();
  }

  function advanceLayout(now) {
    if (layout.progress === 1) return;
    const id = 3 * layoutTarget;
    const tracked = !flight && layoutTarget >= 0 && simulation.camera.mode === "orbit";
    const x = tracked ? layout.offset(id) : 0, z = tracked ? layout.offset(id + 2) : 0;
    const previousProgress = layout.progress;
    layout.advance(now, reduced.matches);
    if (layout.progress === previousProgress) return;
    if (tracked) {
      simulation.camera.center[0] += layout.offset(id) - x;
      simulation.camera.center[2] += layout.offset(id + 2) - z;
    }
    dirty = labelsDirty = pickDirty = true;
  }

  function changeLayout(mode) {
    const now = performance.now();
    // Update the displayed camera and blend before reversing an in-progress switch.
    advanceLayout(now);
    layoutTarget = flight?.id ?? selection?.id ?? cameraTarget;
    if (!renderer.switchLayout(mode, now, false)) return false;
    advanceLayout(now);
    dirty = labelsDirty = pickDirty = true;
    showLayout();
    return true;
  }

  $("layout").onchange = () => {
    const mode = layoutFor(world, $("layout").value);
    if (!changeLayout(mode)) return;
    const url = new URL(getHref());
    url.searchParams.set("layout", mode);
    history.replaceState(history.state, "", url);
  };
  function changeColour(mode) {
    if (!renderer.setColour(colourFor(world, mode))) return false;
    describeLegend();
    dirty = true;
    return true;
  }
  $("colour").onchange = () => {
    if (changeColour($("colour").value)) history.replaceState(history.state, "", colourURL(getHref(), renderer.colourMode));
  };
  $("pixel-cap").textContent = `Drawing buffer capped at ${settings.quality === "1x" ? 1 : MAX_PIXEL_RATIO}× CSS pixels.`;
  const remember = (name, value) => {
    settings[name] = value;
    if (!legacy) saveSetting(name, value);
  };
  // Map facts: what height, the ground and colour mean here. Its link opens the Key on the Layout tab, where the
  // world's own long explanation is (for rh, "Why a ring").
  facts = mapFacts(root, settings, remember, "Why it looks like this: open Key", () => {
    if ($("info").hidden) $("info-toggle").click();
    showInfoTab($("info-tab-layout"), true);
    $("explanation").querySelector(".why")?.scrollIntoView({ block: "nearest" });
  }, signal);
  updateFacts();
  // Whole proof in View: the same World detail setting as the settings screen (the standalone page: detail=whole in
  // its address). Turning it on asks the existing Load question again, even after Not now; off hides the layer.
  $("whole-toggle").onclick = () => {
    const on = !wholeWanted();
    if (legacy) {
      const url = new URL(getHref());
      if (on) url.searchParams.set("detail", "whole");
      else url.searchParams.delete("detail");
      history.replaceState(history.state, "", url);
      if (on) params.set("detail", "whole");
      else params.delete("detail");
    } else if (on) remember("worldDetail", "whole");
    else {
      delete settings.worldDetail;
      saveSetting("worldDetail", "summit");
    }
    if (on) fullSession.ask(worldId);
    showFull();
  };
  const infoTabs = [...$("info-tabs").querySelectorAll('[role="tab"]')];
  function showInfoTab(tab, focus = false) {
    for (const other of infoTabs) {
      const on = other === tab;
      other.setAttribute("aria-selected", on);
      other.tabIndex = on ? 0 : -1;
      $(other.getAttribute("aria-controls")).hidden = !on;
    }
    if (focus) tab.focus();
  }
  infoTabs.forEach((tab, index) => {
    tab.onclick = () => showInfoTab(tab);
    tab.onkeydown = e => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      showInfoTab(infoTabs[(index + step + infoTabs.length) % infoTabs.length], true);
    };
  });
  function showInfo(open) {
    $("info").hidden = !open;
    pressed("info-toggle", open);
  }
  showInfo(typeof settings.infoPanel === "boolean" ? settings.infoPanel : innerHeight >= 700 && innerWidth >= 700);
  $("info-toggle").onclick = () => {
    showInfo($("info").hidden);
    remember("infoPanel", !$("info").hidden);
  };
  $("info-close").onclick = () => {
    showInfo(false);
    remember("infoPanel", false);
    $("info-toggle").focus();
  };
  function showLegend(open) {
    $("legend-block").hidden = !open;
    pressed("legend-toggle", open);
  }
  showLegend(settings.legend !== false);
  $("legend-toggle").onclick = () => {
    const open = $("legend-block").hidden;
    showLegend(open);
    remember("legend", open);
  };
  function showGates(open) {
    renderer.showGates = open;
    pressed("gates-toggle", open);
    $("gate-key").hidden = !open || !atlas?.gates.has(worldId);
    if (!open && selection && nodes[selection.id]?.gateway) select(-1);
    dirty = pickDirty = true;
  }
  showGates(settings.gates !== false);
  $("gates-toggle").onclick = () => {
    showGates(renderer.showGates === false);
    remember("gates", renderer.showGates);
  };
  // Camera speed: a base set here, Z held for much slower, Shift held for faster in free roam.
  const SPEEDS = ["0.2", "0.5", "1", "2.5"];
  $("speed").value = SPEEDS.includes(String(settings.cameraSpeed)) ? String(settings.cameraSpeed) : "1";
  simulation.speed = Number($("speed").value);
  $("speed").onchange = () => {
    simulation.speed = Number($("speed").value);
    remember("cameraSpeed", simulation.speed);
  };
  const rate = () => (simulation.speed || 1) * (simulation.keys.has("z") ? 0.2 : 1);
  pressed("flow", flow);

  function updateFocus(next, selected = null) {
    activeFocus = next;
    focusSelection = selected;
    if (next) renderer.setFocus(next, selected, preview);
    setLabels(next ? focusLabels(world, next) : realmLabels);
    dirty = true;
  }

  function updatePreview() {
    const next = pointedRoad ?? focusedRoad;
    if (preview === next) return;
    preview = next;
    renderer.setFocus(activeFocus, focusSelection, preview);
    dirty = true;
  }

  function updateHover(id, point, now = performance.now(), full = -1) {
    const tip = $("tip");
    const changed = hover !== id || hoverFull !== full;
    if (changed) {
      hover = id;
      hoverFull = full;
      hoverReady = id < 0 ? Infinity : now + 120;
      setHoverText();
    }
    const hidden = (id < 0 && full < 0) || !point;
    if (tip.hidden !== hidden) {
      tip.hidden = hidden;
      if (measuring) measuring.domWrites++;
    }
    if (!hidden) {
      const left = Math.max(4, Math.min(point.x + 12, innerWidth - tip.offsetWidth - 8)) + "px";
      const top = Math.max(4, Math.min(point.y + 14, innerHeight - tip.offsetHeight - 8)) + "px";
      if (tip.style.left !== left) {
        tip.style.left = left;
        if (measuring) measuring.domWrites++;
      }
      if (tip.style.top !== top) {
        tip.style.top = top;
        if (measuring) measuring.domWrites++;
      }
    }
  }

  function setHoverText() {
    if (hoverFull >= 0 && renderer.full) {
      $("tip").textContent = fullLabel(hoverFull);
      if (measuring) measuring.domWrites++;
      return;
    }
    const n = nodes[hover];
    const snippet = n ? hoverText(n.name) : "";
    $("tip").textContent = n ? labelOf(n) + conditionalSuffix(n) + (snippet ? " · " + snippet : "") : "";
    if (measuring) measuring.domWrites++;
  }

  function loadCard(box, n) {
    showPlaceTexts(box.querySelector(".place-texts"), n).then(() => {
      if (!signal.aborted && hover >= 0) {
        setHoverText();
        updateHover(hover, pointer);
      }
    });
  }

  function layoutNodes() {
    return layout.classic ? nodes : nodes.map((n, i) => ({
      x: n.x + layout.offset(3 * i), y: n.y + layout.offset(3 * i + 1), z: n.z + layout.offset(3 * i + 2),
    }));
  }

  function setMode(mode) {
    flight = null;
    simulation.setMode(mode, layoutNodes(), world.ids, canvas.clientWidth, canvas.clientHeight);
    pressed("orbit", mode === "orbit");
    pressed("roam", mode === "roam");
    dirty = pickDirty = true;
  }

  function realmChanged() {
    flight = null;
    cameraTarget = layoutTarget = -1;
    selection = null;
    clearFullSelection();
    renderer.fullVisible = world.stack.length === 1;
    activeFocus = focusSelection = null;
    preview = pointedRoad = focusedRoad = undefined;
    setDepthControls();
    $("selection").hidden = true;
    pointer = null;
    updateHover(-1, null);
    renderer.setRealm(world);
    simulation.refit(world.layoutBounds(layout), layoutNodes(), world.ids, canvas.clientWidth, canvas.clientHeight);
    const nav = $("crumbs");
    nav.replaceChildren();
    world.stack.forEach((realm, index) => {
      if (index) nav.append("›");
      const button = document.createElement("button");
      button.textContent = (index ? "" : "⌂ ") + realm.name;
      if (index === world.stack.length - 1) button.setAttribute("aria-current", "location");
      button.onclick = () => { if (navigation.back(index)) $("crumbs").lastElementChild.focus(); };
      nav.append(button);
    });
    places.replaceChildren(preparedOptions || placeOptions(world));
    preparedOptions = null;
    const stoneNames = new Set(world.labels.length ? world.ids.filter(id => renderer.isStone(id)).map(id => nodes[id].name) : []);
    realmLabels = world.labels.filter(label => !stoneNames.has(label.name));
    if (raid) for (const [id, kind] of raid.scaffolds) {
      if (world.visible(id)) realmLabels.push({ ...nodes[id], layoutIndex: id, text: `${kind} · ${nodes[id].name}`,
        colour: "var(--dim)", top: true });
    }
    if (!realmLabels[0]?.districtSize) realmLabels = realmLabels.slice(0, 40);
    setLabels(realmLabels);
    renderer.setFlow(world.litRoads(-1));
    dirty = true;
  }

  function placeOptions({ ids, nodes }) {
    const options = document.createDocumentFragment();
    options.append(new Option("Choose a place", ""));
    for (const id of [...ids].sort((a, b) => nodes[a].name.localeCompare(nodes[b].name))) {
      options.append(new Option(labelOf(nodes[id]) + conditionalSuffix(nodes[id]), id));
    }
    return options;
  }

  function labelEntry(label) {
    const element = document.createElement("span");
    element.textContent = label.text;
    if (label.districtSize) element.className = "district";
    if (label.colour) element.style.color = label.colour;
    if (measuring) measuring.domWrites += label.colour ? 2 : 1;
    return { label, element, index: world.layoutIndex(label), width: 0, height: 0, point: new Float64Array(3),
      visible: false, left: 0, top: 0, drawnLeft: NaN, drawnTop: NaN };
  }

  function setLabels(next) {
    labels = next.slice().sort(districtLabelOrder).map(labelEntry);
    $("labels").replaceChildren(...labels.map(({ element }) => element));
    if (measuring) measuring.domWrites++;
    labelsDirty = true;
  }

  function placeAt(point, view = lastView || cssView()) {
    const rect = canvas.getBoundingClientRect();
    return renderer.pick(view, point.x - rect.left, point.y - rect.top);
  }

  function openGround(n) {
    const ground = $("ground"), value = Object.hasOwn(style.encounters || {}, n.name) && style.encounters[n.name];
    const href = value ? new URL(value, getHref()) : null;
    const enc = href && href.origin === location.origin && /^https?:$/.test(href.protocol);
    const description = n.role === "axiom" ? "An axiom: accepted without proof. This is the floor of the world."
      : n.role === "bedrock" ? "Bedrock: part of Lean's logic or core types."
      : `rank ${n.rank}. Nothing further to enter here: this is ground.`;
    ground.innerHTML = `<h2 id="ground-title">${esc(n.name)}</h2><p class="dim">${kindOf(n)} · ${esc(description)}</p>` +
      '<div class="place-texts"></div>' +
      '<details class="anatomy-card"><summary>Proof anatomy</summary></details>' +
      '<details class="audit-card"><summary>Statement audit</summary></details>' +
      (enc ? `<p>An encounter is bound to this place.</p><a href="${esc(encounterHref(href))}">play the encounter</a>` :
        "<p>No encounter is bound to this place yet. The game screen opens here once one is written.</p>") +
      '<form method="dialog"><button>close</button></form>';
    if (!ground.open) ground.showModal();
    anatomyCard(ground, nodes.indexOf(n));
    attachAudit(ground, n.name, worldId);
    loadCard(ground, n);
  }

  function enter(id) {
    if (id < 0 || transition) return;
    if (fullIndex(id) >= 0) return selectFull(fullIndex(id));
    if (nodes[id].gateway) select(id);
    else if (!navigation.enter(id)) openGround(nodes[id]);
  }

  function openAtlas() { if (!transition) openWorld(null); }

  function back() {
    if (transition || preparing) return;
    if (trail.length > 1) {
      const id = nodes.findIndex(node => node.gateway?.key === trail.at(-1).gate);
      if (id >= 0) void travel(id, true);
    } else if (!navigation.back()) openAtlas();
  }

  function worldSearch(nodes) {
    return createSearch(buildIndex(nodes.map(node => node.gateway ? { ...node, name: placeAddress(node) } : node)));
  }

  function bindWorld(nextSearch = worldSearch(nodes)) {
    navigation = createPlaceNavigation(world, history, getHref, (id, message) => {
      if ($("ground").open) $("ground").close();
      $("address-note").textContent = message;
      realmChanged();
      if (id >= 0) select(id);
    });
    search = nextSearch;
    describeWorld();
    $("raid").hidden = !raid;
    if (raid) showRaid($("raid"), raid, new URL(initialRaid, getHref()).href, id => {
      if (!world.visible(id)) navigation.back(0);
      if (simulation.camera.mode !== "orbit") setMode("orbit");
      const { center, zoom } = simulation.camera;
      cameraTarget = layoutTarget = id;
      flight = { id, center, zoom, target: position(nodes[id]), targetZoom: Math.min(12, Math.max(zoom, 2)),
        start: performance.now() };
      select(id, "needs");
    });
  }

  async function travel(id, returning = false) {
    if (transition || preparing) return;
    const from = nodes[id], gate = from.gateway;
    preparing = true;
    try {
      $("address-note").textContent = `Loading ${gate.destination}…`;
      const targetScene = atlas.cache ? await atlas.cache.get(gate.to) :
        await loadScene(gate.to, null, atlas.regions.get(gate.to).source);
      if (signal.aborted) return;
      const target = new World(gatewayScene(targetScene, gate.to, atlas, kinds));
      const gateId = target.nodes.findIndex(node => node.gateway?.key === gate.key);
      if (gateId < 0) throw new Error("The destination is missing its gateway.");
      if (!world.visible(id)) navigation.back(0);
      flight = null;
      simulation.keys.clear();
      simulation.taps.clear();
      simulation.wheel = 0;
      const camera = lastCamera || simulation.sample().camera;
      simulation.previous = simulation.camera = camera;
      const view = cssView(), point = project(from, view);
      const visible = point && point[0] >= 11 && point[0] <= view.width - 11 &&
        point[1] >= 11 && point[1] <= view.height - 11;
      const center = position(from);
      const eye = center.map((value, axis) => value - view.axes[2][axis] * camera.span);
      const approach = visible ? null : { ...camera, center, eye };
      transition = { id, from, targetScene, target, gateId, returning, camera, approach,
        options: placeOptions(target), search: worldSearch(target.nodes),
        stage: approach ? "approach" : "out", start: null };
      pointer = null;
      updateHover(-1, null);
      canvas.focus({ preventScroll: true });
      root.querySelector(".toolbar").inert = true;
      canvas.parentElement.classList.add("folding");
      if (reduced.matches) foldFrame(performance.now());
    } catch (error) {
      finishTravel();
      $("address-note").textContent = `Could not go through the gateway. ${error.message}`;
    } finally {
      preparing = false;
    }
  }

  function replaceWorld(move) {
    const camera = simulation.sample().camera;
    const view = cssView(), oldRect = canvas.getBoundingClientRect();
    const point = project(move.from, view) || [view.width / 2, view.height / 2];
    const gate = move.target.nodes[move.gateId];
    trail = gatewayRoute(trail, move.from.gateway.to, move.from.gateway.key, move.returning);
    worldId = source = trail.at(-1).world;
    scene = move.targetScene;
    world = move.target;
    ({ style, nodes } = world);
    raid = worldId === initialWorld ? initialBoard : null;
    renderer.raid = raid;
    const requestedLayout = new URL(getHref()).searchParams.get("layout");
    renderer.setWorld(world, requestedLayout);
    renderer.colourMode = colourFor(world, new URL(getHref()).searchParams.get("colour"));
    const url = atlasURL(getHref(), worldId, placeAddress(gate));
    if (raid) url.searchParams.set("raid", initialRaid);
    history.pushState({ atlasTrail: trail }, "", url);
    preparedOptions = move.options;
    bindWorld(move.search);
    navigation.restore();
    const rect = canvas.getBoundingClientRect();
    const offset = [rect.left - oldRect.left, rect.top - oldRect.top];
    simulation.previous = simulation.camera = gatewayCamera(camera, move.from, gate, world.layoutBounds(layout).span,
      [canvas.clientWidth, canvas.clientHeight], point, offset);
    move.id = cameraTarget = layoutTarget = move.gateId;
    showFull();
  }

  function finishTravel() {
    transition = null;
    root.querySelector(".toolbar").inert = false;
    canvas.parentElement.classList.remove("folding");
    $("labels").parentElement.style.removeProperty("--label-opacity");
    dirty = pickDirty = true;
  }

  // The whole proof (full.js). With World detail "Whole proof" in the settings (the standalone page: detail=whole) and
  // a world that has a whole-proof file, the viewer asks once per visit, then streams the file into a point layer
  // under the summit. Its places can be found and selected; they have no roads, so enter place stays off for them.
  const wholeProof = document.createElement("div");
  wholeProof.id = "whole-proof";
  wholeProof.className = "whole-proof";
  wholeProof.setAttribute("role", "group");
  wholeProof.setAttribute("aria-label", "Whole proof");
  wholeProof.hidden = true;
  const wholeText = document.createElement("p");
  wholeText.setAttribute("role", "status");
  wholeText.tabIndex = -1;
  wholeProof.append(wholeText);
  status.after(wholeProof);
  const placeCount = new Intl.NumberFormat("en");
  // A picked id past the summit's places is a whole-proof place (Renderer.pick numbers them after the nodes).
  function fullIndex(id) {
    return renderer.full && id >= nodes.length ? id - nodes.length : -1;
  }
  function fullLabel(i) {
    const places = renderer.full.places;
    return `${places.name(i)} · rank ${places.ranks[i]} · ${WHOLE_PROOF_NOTE}`;
  }

  function showWholeProof(text, buttons = []) {
    wholeText.textContent = text;
    wholeProof.replaceChildren(wholeText, ...buttons);
    wholeProof.hidden = !text;
  }

  const wholeWanted = () => $("whole-toggle").getAttribute("aria-pressed") === "true";

  function showFull() {
    fullWatch?.();
    fullWatch = null;
    const wanted = legacy ? params.get("detail") === "whole" : worldDetailOf(settings) === "whole";
    // View's Whole proof toggle, only in a world that has a whole-proof file. Off (or another world) drops the layer.
    $("whole-toggle").hidden = !fullWorldFor(worldId);
    pressed("whole-toggle", wanted);
    if (renderer.full && (renderer.full.world !== worldId || !wanted)) {
      clearFullSelection();
      renderer.clearFull();
      dirty = pickDirty = true;
      updateFacts();
    }
    const offer = fullSession.offer(worldId, wanted);
    if (!offer || offer.answer === "later") return showWholeProof("");
    if (!canUnpack()) {
      return showWholeProof("This browser cannot unpack the whole-proof file (no DecompressionStream). " +
        "The summit is shown as before.");
    }
    if (offer.answer === "load") return loadFull(offer.entry);
    const load = document.createElement("button"), later = document.createElement("button");
    load.textContent = "Load";
    later.textContent = "Not now";
    const world = worldId;
    load.onclick = () => {
      fullSession.answer(world, "load");
      loadFull(offer.entry);
      wholeText.focus();
    };
    later.onclick = () => {
      fullSession.answer(world, "later");
      showWholeProof("");
      canvas.focus({ preventScroll: true });
    };
    showWholeProof(fullQuestion(offer.entry), [load, later]);
  }

  function loadFull(entry) {
    const world = worldId, total = placeCount.format(entry.places);
    let shown = 0;
    const job = fullSession.load(world, progress => streamFull(fullURL(entry), {
      palette: districtPalette(style), height: scene.ground?.height ?? 1, capacity: entry.places, onProgress: progress }));
    const current = () => !signal.aborted && worldId === world;
    const update = places => {
      if (!current()) return;
      if (renderer.full?.places !== places) {
        renderer.setFull(places);
        renderer.full.world = world;
      } else renderer.updateFull();
      dirty = pickDirty = true;
      const now = performance.now();
      if (now - shown > 250) {
        shown = now;
        showWholeProof(`Whole proof: ${placeCount.format(places.count)} of ${total} places loaded…`);
        updateFacts();
      }
    };
    const stop = () => job.listeners.delete(update);
    job.listeners.add(update);
    fullWatch = stop;
    signal.addEventListener("abort", stop, { once: true });
    if (job.places) update(job.places);
    else showWholeProof(`Whole proof: loading ${total} places…`);
    job.done.then(places => {
      stop();
      if (!current()) return;
      update(places);
      updateFacts();
      showWholeProof(`Whole proof: ${placeCount.format(places.count)} places added under the summit, without roads.`);
    }, error => {
      stop();
      if (current()) showWholeProof(`The whole proof could not be loaded. ${error.message}`);
    });
  }

  function clearFullSelection() {
    if (fullSelection < 0) return;
    fullSelection = -1;
    renderer.selectFull(-1);
    for (const id of ["enter", "inspect"]) {
      $(id).disabled = false;
      $(id).removeAttribute("title");
    }
    dirty = true;
  }

  // Select a whole-proof place: its name and rank in the selection panel, the point drawn large and on top.
  function selectFull(i, fly = false) {
    const places = renderer.full?.places;
    if (!places || i < 0 || i >= renderer.full.count) return;
    select(-1);
    fullSelection = i;
    renderer.selectFull(i);
    const box = $("selection");
    box.innerHTML = `<h2 tabindex="-1">${esc(places.name(i))}</h2>` +
      `<p class="dim">rank ${places.ranks[i]} · ${esc(places.district(i))}</p>` +
      `<p>Whole-proof place: roads not loaded. The whole proof brings each place's name, rank and position only; ` +
      "select a place of the summit to follow its roads.</p>" +
      '<details class="audit-card"><summary>Statement audit</summary></details>' +
      '<button data-mode="close">close</button>';
    attachAudit(box, places.name(i), worldId);
    box.hidden = false;
    box.querySelector("button").onclick = () => {
      select(-1);
      canvas.focus({ preventScroll: true });
    };
    for (const id of ["enter", "inspect"]) {
      $(id).disabled = true;
      $(id).title = "Whole-proof place: roads not loaded";
    }
    if (fly) {
      if (simulation.camera.mode !== "orbit") setMode("orbit");
      const { center, zoom } = simulation.camera, p = places.positions;
      flight = { id: -1, center, zoom, target: [p[3 * i], p[3 * i + 1], p[3 * i + 2]],
        targetZoom: Math.min(12, Math.max(zoom, 2)), start: performance.now() };
    }
    dirty = true;
  }

  function openFull(i) {
    if (world.stack.length > 1) navigation.back(0);
    selectFull(i, true);
    $("selection").querySelector("h2")?.focus();
  }

  const initialWorld = worldId, initialBoard = raid;
  let lastCamera;
  bindWorld();
  function restoreAddress() {
    const url = new URL(getHref());
    if (url.searchParams.has("atlas") || (url.searchParams.get("scene") || null) !== source) {
      reload();
      return;
    }
    if (transition) finishTravel();
    changeLayout(layoutFor(world, url.searchParams.get("layout")));
    changeColour(url.searchParams.get("colour"));
    if (history.state?.atlasTrail?.at(-1)?.world === worldId) {
      trail = history.state.atlasTrail;
      describeWorld();
    }
    navigation.restore();
  }
  if (legacy) {
    window.addEventListener("popstate", restoreAddress, { signal });
    window.addEventListener("hashchange", restoreAddress, { signal });
  }
  // The place search also finds whole-proof places once their layer is in (exact names and name prefixes).
  wireSearch($("place-search"), query => {
    const found = search(query), places = renderer.full?.places;
    return places && found.length < 20 ? found.concat(places.search(query, 20 - found.length)) : found;
  }, (name, place) => place?.full >= 0 && renderer.full ? openFull(place.full) : navigation.open(name));
  $("atlas-button").onclick = openAtlas;
  $("back").onclick = back;

  function select(id, mode = selection?.mode || "needs") {
    if (fullIndex(id) >= 0) return selectFull(fullIndex(id));
    clearFullSelection();
    const box = $("selection");
    if (selection?.id !== id) depth = 1;
    const hadPreview = preview !== undefined;
    preview = pointedRoad = focusedRoad = undefined;
    selection = id < 0 ? null : world.selection(id, mode);
    setDepthControls();
    box.hidden = !selection;
    if (!selection) {
      hoverReady = Infinity;
      if (activeFocus && hadPreview) renderer.setFocus(activeFocus, focusSelection);
      dirty = true;
      return;
    }
    places.value = String(id);
    updateFocus(world.focus(id, mode, depth), selection);
    const { needs, impact, chain, reading } = selection, n = nodes[id];
    const item = i => `<li>${esc(nodes[i].name)} <span class="dim">${nodes[i].rank}${conditionalSuffix(nodes[i])}</span></li>`;
    const focus = box.contains(document.activeElement) && document.activeElement.dataset.mode;
    box.innerHTML = `<h2 tabindex="-1">${esc(n.name)}</h2><p class="dim">${kindOf(n)} · rank ${n.rank}</p>` +
      `<button data-mode="needs" aria-pressed="${mode === "needs"}">needs ${needs.size - 1}</button> ` +
      `<button data-mode="impact" aria-pressed="${mode === "impact"}">impact ${impact.size - 1}</button> ` +
      '<button data-mode="close">close</button> ' +
      '<button data-mode="copy">copy address</button> <span role="status"></span>' +
      (n.gateway ? `<p>${esc(n.info)} <button data-mode="travel">Go through</button></p>` : "") +
      foundationPanel(world.composition, n) +
      '<div class="place-texts"></div>' +
      '<details class="anatomy-card"><summary>Proof anatomy</summary></details>' +
      '<details class="audit-card"><summary>Statement audit</summary></details>' +
      (isConditional(n) ? `<p>${conditionalText(n)}</p><ul>${(n.unproved || [])
        .map(name => `<li>${esc(name)}</li>`).join("")}</ul>` : "") +
      '<div class="neighbours"></div>' +
      `<p><b>Longest chain down</b> (${chain.length - 1} steps)</p><ol>${chain.map(item).join("")}</ol>` +
      `<p><b>Reading order</b> (lowest first, ${reading.length})</p><ol>${reading.slice(0, 25).map(item).join("")}</ol>` +
      (reading.length > 25 ? `<p class="dim">… ${reading.length - 25} more</p>` : "");
    for (const button of box.querySelectorAll("button[data-mode]")) {
      button.onclick = () => {
        if (button.dataset.mode === "close") {
          select(-1);
          $("inspect").focus();
        } else if (button.dataset.mode === "copy") {
          const address = history.address(addressURL(getHref(), placeAddress(n))).href;
          const feedback = box.querySelector('[role="status"]');
          copyAddress(address, feedback);
        } else if (button.dataset.mode === "travel") void travel(id);
        else select(id, button.dataset.mode);
      };
      if (button.dataset.mode === focus) button.focus();
    }
    anatomyCard(box, id);
    attachAudit(box, n.name, worldId);
    const neighbours = box.querySelector(".neighbours");
    for (const [direction, title] of [["down", "Stands on"], ["up", "Used by"]]) {
      const heading = document.createElement("h3"), list = document.createElement("ul");
      heading.textContent = title;
      neighbours.append(heading, list);
      const ids = world.neighbours(id, direction).sort((a, b) => nodes[a].name.localeCompare(nodes[b].name));
      if (!ids.length) {
        const empty = document.createElement("li");
        empty.textContent = "None here";
        list.append(empty);
      }
      for (const other of ids) {
        const item = document.createElement("li"), button = document.createElement("button");
        const road = { id: other, direction };
        button.textContent = `${nodes[other].name} · ${kindOf(nodes[other])}${conditionalSuffix(nodes[other])}`;
        button.onpointerenter = () => { pointedRoad = road; updatePreview(); };
        button.onpointerleave = () => { pointedRoad = undefined; updatePreview(); };
        button.onfocus = () => { focusedRoad = road; updatePreview(); };
        button.onblur = () => { focusedRoad = undefined; updatePreview(); };
        button.onclick = () => { select(other); box.querySelector("h2").focus(); };
        item.append(button);
        list.append(item);
      }
    }
    loadCard(box, n);
  }

  function setDepthControls() {
    for (const button of depthButtons) {
      button.disabled = !selection;
      button.setAttribute("aria-pressed", Boolean(selection) && Number(button.dataset.depth) === depth);
    }
    $("depth-value").textContent = selection ? (depth ? String(depth) : "all") : "—";
  }

  function setDepth(next) {
    if (!selection || depth === next) return;
    depth = next;
    setDepthControls();
    updateFocus(world.focus(selection.id, selection.mode, depth), selection);
  }
  for (const button of depthButtons) button.onclick = () => setDepth(Number(button.dataset.depth));

  async function copyAddress(address, feedback) {
    try {
      await navigator.clipboard.writeText(address);
      feedback.textContent = "Address copied.";
    } catch {
      const field = document.createElement("input");
      field.type = "text";
      field.readOnly = true;
      field.value = address;
      field.setAttribute("aria-label", "Place address");
      feedback.textContent = "Copy this address: ";
      feedback.append(field);
      field.focus();
      field.select();
    }
  }

  const placeId = () => places.value === "" ? -1 : Number(places.value);
  places.onchange = () => { pointer = null; updateHover(placeId(), null); };
  $("enter").onclick = () => enter(placeId());
  $("inspect").onclick = () => select(placeId());
  $("orbit").onclick = () => setMode("orbit");
  $("roam").onclick = () => setMode("roam");
  $("flow").onclick = () => { flow = !flow; pressed("flow", flow); dirty = true; };
  function updateMotion() {
    if (reduced.matches) { flow = false; pressed("flow", false); }
    dirty = true;
  }
  motion.addEventListener("change", updateMotion, { signal });
  function updateTheme() {
    renderer.updateTheme();
    describeLegend();
    updateRoadKey();
    const amount = renderer.focusAmount;
    renderer.setRealm(world);
    if (activeFocus) renderer.setFocus(activeFocus, focusSelection, preview);
    renderer.focusAmount = amount;
    renderer.setFlow(world.litRoads(-1));
    dirty = true;
  }
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", updateTheme, { signal });

  const pointAt = e => ({ x: e.clientX, y: e.clientY });
  const fingers = new Map();
  let drag = null, pinch = 0, moved = 0, trace = [];
  const c = () => simulation.camera;
  // Inputs add to the eased targets, so quick wheel turns and key presses accumulate.
  const goal = () => (simulation.adopt(), simulation.goal);
  function zoom(value) {
    flight = null;
    if (value < 0.3 && world.stack.length > 1) navigation.back();
    else simulation.zoom(value);
    dirty = pickDirty = true;
  }

  canvas.addEventListener("pointerdown", e => {
    if (transition) return;
    if (e.button === 1) { e.preventDefault(); navigation.back(); return; }
    if (e.button !== 0) return;
    flight = null;
    canvas.focus({ preventScroll: true });
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId, pointAt(e));
    simulation.halt();
    drag = [e.clientX, e.clientY, goal().yaw, goal().pitch];
    trace = [[e.timeStamp, e.clientX, e.clientY]];
    moved = fingers.size > 1 ? 10 : 0;
    canvas.style.cursor = "grabbing";
  }, { signal });
  canvas.addEventListener("pointermove", e => {
    if (transition) return;
    const point = pointAt(e);
    if (fingers.has(e.pointerId)) fingers.set(e.pointerId, point);
    if (fingers.size === 2) {
      const [a, b] = fingers.values(), distance = Math.hypot(a.x - b.x, a.y - b.y);
      if (pinch && distance) {
        if (c().mode === "roam") simulation.wheel += (distance - pinch) * c().span * 0.001 * rate();
        else zoom(goal().zoom * (distance / pinch) ** rate());
      }
      pinch = distance;
    } else if (drag && fingers.size === 1) {
      const dx = point.x - drag[0], dy = point.y - drag[1];
      moved = Math.max(moved, Math.hypot(dx, dy));
      const turn = 0.006 * rate();
      simulation.look(drag[2] + dx * turn, drag[3] + dy * (c().mode === "roam" ? -turn : turn));
      trace.push([e.timeStamp, point.x, point.y]);
      while (trace.length > 2 && e.timeStamp - trace[0][0] > 100) trace.shift();
      dirty = true;
    }
    pointer = point;
    pickDirty = true;
  }, { signal });
  function release(e, allowClick) {
    const click = allowClick && drag && moved < 5 && fingers.size === 1 && fingers.has(e.pointerId);
    // A quick orbit drag keeps turning for a moment after release.
    if (allowClick && drag && moved >= 5 && fingers.size === 1 && c().mode === "orbit" && trace.length > 1) {
      const [t0, x0, y0] = trace[0], [t1, x1, y1] = trace.at(-1), span = (t1 - t0) / 1000;
      if (span > 0.008 && e.timeStamp - t1 < 60) simulation.fling((x1 - x0) / span * 0.006, (y1 - y0) / span * 0.006);
    }
    trace = [];
    fingers.delete(e.pointerId);
    drag = null;
    pinch = 0;
    if (!fingers.size) canvas.style.cursor = "grab";
    if (click && !transition) {
      const id = placeAt(pointAt(e));
      select(id);
    }
    if (e.pointerType === "touch") { pointer = null; updateHover(-1, null); }
  }
  canvas.addEventListener("pointerup", e => release(e, true), { signal });
  canvas.addEventListener("dblclick", e => { if (!transition) enter(placeAt(pointAt(e))); }, { signal });
  canvas.addEventListener("pointercancel", e => release(e, false), { signal });
  canvas.addEventListener("pointerleave", () => { pointer = null; updateHover(-1, null); }, { signal });
  canvas.addEventListener("auxclick", e => e.preventDefault(), { signal });
  canvas.addEventListener("contextmenu", e => {
    e.preventDefault();
    if (transition) return;
    const id = e.clientX || e.clientY ? placeAt(pointAt(e)) : placeId();
    select(id);
  }, { signal });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    if (transition) return;
    if (c().mode === "roam") simulation.wheel -= Math.sign(e.deltaY) * c().span * 0.04 * rate();
    else zoom(goal().zoom * Math.exp(-Math.max(-240, Math.min(240, e.deltaY)) * 0.001 * rate()));
  }, { passive: false, signal });

  const moveKeys = new Set(["w", "a", "s", "d", "q", "e", "shift"]);
  window.addEventListener("keydown", e => {
    // In the game, keys reach the map when focus is in the viewer or nowhere (the page body).
    if (!legacy && !root.contains(e.target) && e.target !== document.body) return;
    if ($("ground").open || e.ctrlKey || e.metaKey || e.altKey || e.target === places ||
        e.target.closest?.("#place-search, input, select, textarea, [contenteditable]")) return;
    const key = e.key.toLowerCase();
    if (transition) {
      if (key === "backspace" || key === "m" || key === "tab") e.preventDefault();
      return;
    }
    if (key === "tab") {
      // Tab on the map switches orbit and free roam; Shift+Tab, and Tab anywhere else, move the focus as usual.
      if (e.shiftKey || !(e.target === canvas || e.target === root || e.target === document.body)) return;
      e.preventDefault();
      setMode(c().mode === "orbit" ? "roam" : "orbit");
      canvas.focus({ preventScroll: true });
      return;
    }
    if (key === "z") { simulation.keys.add("z"); return; }
    if (!e.repeat && key === "l") { $("legend-toggle").click(); return; }
    if (!e.repeat && key === "i") { $("info-toggle").click(); return; }
    if (!e.repeat && key === "g" && !$("gates-toggle").hidden) { $("gates-toggle").click(); return; }
    if (key === "m") { e.preventDefault(); openAtlas(); return; }
    if (key === "escape") {
      if ($("selection").contains(e.target)) $("inspect").focus();
      select(-1);
      return;
    }
    if (selection && /^[0123]$/.test(key)) { e.preventDefault(); setDepth(Number(key)); return; }
    if (key === "backspace") { e.preventDefault(); back(); return; }
    if (moveKeys.has(key) && c().mode === "roam") {
      simulation.keys.add(key);
      if (!e.repeat) simulation.taps.add(key);
      return;
    }
    if (e.target !== canvas) return;
    const step = 0.08 * rate();
    const turn = { arrowleft: [-step, 0], arrowright: [step, 0],
      arrowup: [0, step], arrowdown: [0, -step] }[key];
    if (turn) {
      e.preventDefault();
      flight = null;
      simulation.look(goal().yaw + turn[0], goal().pitch + turn[1]);
      dirty = pickDirty = true;
    } else if (["+", "=", "-"].includes(key)) {
      e.preventDefault();
      if (c().mode === "roam") simulation.wheel += (key === "-" ? -1 : 1) * c().span * 0.04 * rate();
      else zoom(goal().zoom * (key === "-" ? 0.8 : 1.25) ** rate());
    }
  }, { signal });
  window.addEventListener("keyup", e => simulation.keys.delete(e.key.toLowerCase()), { signal });
  window.addEventListener("blur", () => { simulation.keys.clear(); simulation.taps.clear(); }, { signal });
  const observer = new ResizeObserver(() => {
    labels.forEach(l => { l.baseWidth = 0; });
    compassLabels.forEach(l => { l.baseWidth = 0; });
    dirty = pickDirty = labelsDirty = true;
  });
  observer.observe(canvas);
  signal.addEventListener("abort", () => observer.disconnect(), { once: true });

  function layoutLabels(view, entries) {
    // visibility keeps the boxes measurable even while their labels are suppressed.
    for (const entry of entries) {
      if (!entry.baseWidth) {
        entry.baseWidth = entry.element.offsetWidth;
        entry.baseHeight = entry.element.offsetHeight;
        entry.width = entry.baseWidth;
        entry.height = entry.baseHeight;
      }
      positionLabel(entry, view, layout);
    }
    resolveDistrictLabels(entries);
    for (const entry of entries) {
      const { element, visible, left, top } = entry;
      const visibility = visible ? "" : "hidden";
      if (element.style.visibility !== visibility) {
        element.style.visibility = visibility;
        if (measuring) measuring.domWrites++;
      }
      if (!visible) continue;
      const opacity = entry.fade ? Math.round((1 - entry.fade) * 20) / 20 : 1;
      if (opacity !== entry.opacity) {
        entry.opacity = opacity;
        element.style.opacity = opacity === 1 ? "" : String(opacity);
        if (measuring) measuring.domWrites++;
      }
      const scale = Math.round((entry.scale ?? 1) * 1000) / 1000;
      if (left !== entry.drawnLeft || top !== entry.drawnTop || scale !== entry.drawnScale) {
        entry.drawnLeft = left;
        entry.drawnTop = top;
        entry.drawnScale = scale;
        element.style.transform = `translate(${left}px,${top}px)` + (scale === 1 ? "" : ` scale(${scale})`);
        if (measuring) measuring.domWrites++;
      }
    }
  }

  function foldFrame(now) {
    const move = transition;
    if (reduced.matches) {
      if (move.stage !== "in") {
        if (move.approach) simulation.previous = simulation.camera = move.approach;
        replaceWorld(move);
      }
      finishTravel();
      return null;
    }
    move.start ??= now;
    if (move.stage === "approach") {
      const t = Math.min(1, (now - move.start) / 350);
      const f = t * t * (3 - 2 * t);
      const { camera, approach } = move;
      const mix = (a, b) => a.map((value, axis) => value + (b[axis] - value) * f);
      simulation.previous = simulation.camera = { ...camera, center: mix(camera.center, approach.center),
        eye: mix(camera.eye, approach.eye) };
      if (t === 1) {
        move.stage = "out";
        move.start = now;
      }
      return null;
    }
    const amount = Math.min(1, (now - move.start) / 400);
    if (move.stage === "out" && amount === 1) {
      replaceWorld(move);
      move.stage = "in";
      move.start = now;
      return { id: move.id, opacity: 1 };
    }
    if (move.stage === "in" && amount === 1) {
      finishTravel();
      return null;
    }
    return { id: move.id, opacity: move.stage === "out" ? amount : 1 - amount };
  }

  let selfTestDone = false;
  let previous = performance.now(), deadline = 0, request = 0;
  // The benchmark starts after a warm-up, so first-frame costs after the self-test (shader warm-up,
  // resizes back from the test viewport, late fetches) do not count as the steady frame rate.
  const BENCHMARK_WARMUP_MS = 1000;
  let benchmarking = params.has("benchmark") || params.has("bench"), benchmarkStart = null, benchmarkFrames = 0;
  let benchmarkReady = null, benchmarkLast = null, benchmarkIntervals = [];
  let meterStart = null, meterFrames = 0, factsStart = null, factsFrames = 0;
  function frame(now) {
    // Map facts' frame rate: frame callbacks per second, refreshed about twice a second.
    if (facts?.shown && !document.hidden) {
      factsStart ??= now;
      if (now - factsStart >= 500) {
        facts.rate(factsFrames * 1000 / (now - factsStart));
        factsStart = now;
        factsFrames = 0;
      }
      factsFrames++;
    } else {
      factsStart = null;
      factsFrames = 0;
    }
    if (settings.meter && !document.hidden) {
      meterStart ??= now;
      if (now - meterStart >= 1000) {
        $("benchmark-rate").textContent = `${Math.round(meterFrames * 1000 / (now - meterStart))} fps · frame callbacks`;
        meterStart = now;
        meterFrames = 0;
      }
      meterFrames++;
    }
    const started = profile && !profile.done ? performance.now() : 0;
    profile?.poll(now);
    const slow = document.hidden || reduced.matches;
    const interval = 1000 / 30;
    // Let foreground rAF pace rendering so timestamp jitter does not skip a refresh.
    if (!slow || now + 0.25 >= deadline) {
      deadline = slow ? (deadline && now - deadline < interval ? deadline + interval : now + interval) : 0;
      measuring = profile && selfTestDone && !profile.end && !document.hidden ? profile : null;
      if (measuring) profile.start ??= now;
      let before = measuring ? performance.now() : 0;
      const elapsed = Math.max(0, now - previous);
      simulation.smooth = !reduced.matches;
      simulation.advance(elapsed / 1000);
      previous = now;
      advanceLayout(now);
      if (flight) {
        const t = reduced.matches ? 1 : Math.min(1, Math.max(0, (now - flight.start) / 450));
        const f = t * t * (3 - 2 * t);
        const { center, zoom, target, targetZoom, id } = flight;
        simulation.camera = { ...simulation.camera, center: [
          center[0] + (target[0] + layout.offset(3 * id) - center[0]) * f,
          center[1] + (target[1] - center[1]) * f,
          center[2] + (target[2] + layout.offset(3 * id + 2) - center[2]) * f],
          zoom: zoom + (targetZoom - zoom) * f };
        if (t === 1) flight = null;
      }
      const fold = transition ? foldFrame(now) : null;
      if (transition) $("labels").parentElement.style.setProperty("--label-opacity", 1 - (fold?.opacity ?? 0));
      const { camera, time } = simulation.sample();
      const view = viewOf(camera);
      const changed = !sameView(view, lastView);
      if (measuring) profile.cpu.scene += performance.now() - before;
      renderer.profile = measuring;
      if (pointer && layout.progress === 1 && (pickDirty || changed)) {
        if (renderer.resize(view.width, view.height, pixelRatio(settings)) && measuring) profile.domWrites += 2;
        if (measuring) before = performance.now();
        const id = placeAt(pointer, view), full = fullIndex(id);
        if (measuring) profile.cpu.picking += performance.now() - before;
        if (measuring) before = performance.now();
        updateHover(full >= 0 ? -1 : id, pointer, now, full);
        if (measuring) profile.cpu.overlay += performance.now() - before;
      }
      const ready = hover >= 0 && hoverReady !== Infinity && (reduced.matches || now >= hoverReady);
      if (layout.progress === 1 && !selection && ready && (activeFocus?.id !== hover || focusSelection)) {
        updateFocus(world.focus(hover));
      }
      const amount = focusOpacity(renderer.focusAmount, selection || ready ? 1 : 0, elapsed, reduced.matches);
      if (amount !== renderer.focusAmount) {
        renderer.focusAmount = amount;
        dirty = true;
      }
      if (!amount && activeFocus && !selection && !ready) updateFocus(null);
      const movingFlow = amount < 1 && renderer.hasFlow ||
        amount > 0 && renderer.focusRoads.some(batch => batch.count && !batch.preview);
      if (transition || dirty || changed || (flow && movingFlow) || benchmarking || pickDirty || measuring) {
        if (renderer.resize(view.width, view.height, pixelRatio(settings)) && measuring) profile.domWrites += 2;
        pickDirty = false;
        if (measuring) before = performance.now();
        renderer.draw(view, time, flow, fold);
        lastCamera = camera;
        if (measuring) profile.cpu.draw += performance.now() - before;
        lastView = view;
        if (changed || labelsDirty) {
          if (measuring) before = performance.now();
          layoutLabels(view, labels);
          if (compassLabels.length) layoutLabels(view, compassLabels);
          if (measuring) profile.cpu.overlay += performance.now() - before;
          labelsDirty = false;
        }
        dirty = false;
        if (benchmarking && selfTestDone && !document.hidden) {
          benchmarkReady ??= now + BENCHMARK_WARMUP_MS;
          if (now < benchmarkReady) {
            // warming up
          } else if (benchmarkStart === null) benchmarkStart = benchmarkLast = now;
          else {
            benchmarkFrames++;
            benchmarkIntervals.push(now - benchmarkLast);
            benchmarkLast = now;
            if (now - benchmarkStart >= PROFILE_MS) {
              const gl = renderer.gl, ext = gl.getExtension("WEBGL_debug_renderer_info");
              const fps = (benchmarkFrames * 1000 / (now - benchmarkStart)).toFixed(1);
              const gpu = gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
              const sorted = [...benchmarkIntervals].sort((a, b) => a - b);
              const at = q => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * q))];
              const slow = benchmarkIntervals.filter(ms => ms > 25).length;
              const message = `${fps} fps · frame ${at(0.5).toFixed(1)} ms median, ${at(0.95).toFixed(1)} ms p95, ` +
                `${slow} over 25 ms · ${canvas.width} × ${canvas.height} · flow ${flow ? "on" : "off"} · ${gpu}`;
              $("benchmark-rate").textContent = message;
              if (measuring) profile.domWrites++;
              console.info(message, { frames: benchmarkFrames, elapsedMs: now - benchmarkStart,
                warmupMs: BENCHMARK_WARMUP_MS, intervals: benchmarkIntervals });
              benchmarking = false;
            }
          }
        }
      }
      renderer.profile = null;
    }
    schedule();
    if (measuring) {
      profile.cpu.js += performance.now() - started;
      profile.frames++;
      if (now - profile.start >= PROFILE_MS) profile.end = now;
      measuring = null;
    }
  }

  function schedule() {
    request = document.hidden ? setTimeout(() => frame(performance.now()), 1000 / 30) : requestAnimationFrame(frame);
  }
  document.addEventListener("visibilitychange", () => {
    cancelAnimationFrame(request);
    clearTimeout(request);
    deadline = 0;
    meterStart = factsStart = null;
    meterFrames = factsFrames = 0;
    schedule();
  }, { signal });
  signal.addEventListener("abort", () => {
    cancelAnimationFrame(request);
    clearTimeout(request);
    for (const { query } of profile?.pending ?? []) renderer.gl.deleteQuery(query);
  }, { once: true });
  navigation.restore();
  if (profile) {
    profile.summary.hidden = false;
    profile.summary.textContent = "Measuring frame costs…";
    profile.output.hidden = false;
    profile.output.textContent = "Measuring frame passes…";
  }
  renderer.resize(canvas.clientWidth, canvas.clientHeight, pixelRatio(settings));
  lastView = cssView();
  if (benchmarking || profile || settings.meter) $("benchmark").hidden = false;
  if (benchmarking) $("benchmark-rate").textContent = "Measuring frame rate…";
  schedule();
  status.textContent = legacy || params.has("selftest") ? "Self-test running…" : "";
  showFull();
  if (legacy || params.has("selftest")) void verify();
  else selfTestDone = true;
  return nextHref => {
    const next = new URL(nextHref).searchParams;
    if (next.has("atlas") || (next.get("scene") || null) !== source ||
        ["raid", "bench", "benchmark", "profile", "selftest", "detail"].some(key => next.get(key) !== params.get(key))) return false;
    restoreAddress();
    return true;
  };

  async function verify() {
    try {
      for (const [name, missing] of world.layoutFallbacks) {
        console.warn(`Self-test: places using classic positions for ${name}:`, missing);
      }
      const checks = await selfTest(atlas);
      if (signal.aborted) return;
      status.dataset.state = "pass";
      status.textContent = `Self-test passed (${checks} checks)`;
    } catch (error) {
      if (signal.aborted) return;
      status.dataset.state = "fail";
      status.textContent = `Self-test failed: ${error.message}`;
      console.error(error);
    } finally {
      selfTestDone = true;
    }
  }
}

export function checkPlaceVectors(world, fixture, check) {
  const start = new URL(fixture.query, "https://example.invalid/world3d/index.html").href;
  const entries = [{ href: start, state: null }];
  let current = 0, selected, message;
  const history = {
    get state() { return entries[current].state; },
    pushState(state, _, url) {
      entries.splice(++current, entries.length, { href: url.href, state });
    },
  };
  const navigation = createPlaceNavigation(world, history, () => entries[current].href, (id, note) => {
    selected = world.nodes[id]?.name;
    message = note;
  });
  const setHash = hash => {
    const url = new URL(entries[current].href);
    url.hash = hash;
    history.pushState(null, "", url);
    navigation.restore();
  };
  const inFirstRealm = () => selected === fixture.name && world.realm.name === fixture.name &&
    world.ids.length === fixture.count && world.stack.length === 2;
  navigation.restore();
  check(inFirstRealm(), "query address selects and enters");
  setHash(fixture.unknown);
  check(selected === undefined && world.stack.length === 1 && message === fixture.unknownMessage,
    "unknown address returns to the top level");
  setHash(fixture.hash);
  check(inFirstRealm() && message === "", "hash address selects and enters");
  navigation.enter(world.nodes.findIndex(node => node.name === fixture.nested));
  const nestedURL = new URL(entries[current].href);
  const inNestedRealm = () => selected === fixture.nested && world.realm.name === fixture.nested &&
    world.ids.length === fixture.nestedCount && world.stack.length === 3;
  check(inNestedRealm() && nestedURL.hash === `#p=${fixture.nested}` &&
    nestedURL.searchParams.get("scene") === "ivt" && !nestedURL.searchParams.has("place"),
    "nested realm writes its address");
  current--;
  navigation.restore();
  check(inFirstRealm(), "browser back restores the first realm");
  current++;
  navigation.restore();
  check(inNestedRealm() && world.stack[1].name === fixture.name, "browser forward restores the nested stack");
  const search = createSearch(buildIndex(world.nodes));
  check(search(fixture.search)[0]?.name === fixture.name, "multi-part search ranks the expected place first");
  navigation.back(0);
  check(world.stack.length === 1 && !new URL(entries[current].href).hash, "summit clears the address");
  navigation.open(search(fixture.search)[0].name);
  check(inFirstRealm(), "search result selects and enters");
}

function checkRaidVectors(fixture, check) {
  const world = new World(fixture.scene), raid = buildRaid(fixture.map, world);
  const name = id => world.nodes[id].name;
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const renderer = new Renderer(document.createElement("canvas"), world, raid);
  renderer.resize(420, 320, 1);
  renderer.setRealm(world);
  renderer.setFlow(world.flowRoads);
  check(equal(renderer.places.scaffold.ids.map(id => [name(id), raid.scaffolds.get(id)]), fixture.scaffolds),
    "raid scaffold places and assumption labels");
  check(equal(raid.quests.map(quest => quest.name), fixture.order) &&
    equal(raid.quests.filter(quest => quest.ready).map(quest => quest.name), fixture.map.ready),
    "raid panel impact order and readiness");
  check(raid.complete && equal(world.ids.filter(id => renderer.isStone(id)).map(name).sort(), fixture.assumed),
    "raid assumed places stay stone");
  check(equal(raid.critical.map(({ p, q }) => [name(p), name(q)]), fixture.critical) &&
    renderer.roads[CRITICAL_ROAD].baseCount === fixture.critical.length,
    "raid critical path draws transitive quest edges");
  check(renderer.roads.reduce((count, batch) => count + batch.flowCount, 0) === 1,
    "raid assumed roads receive no walking light");
  const partial = new World({ ...fixture.scene,
    edges: fixture.scene.edges.filter(([p, q]) => name(p) !== "A" || name(q) !== "Q1") });
  const excerpt = buildRaid(fixture.map, partial);
  check(!excerpt.complete && excerpt.unverified.has(partial.nodes.findIndex(node => node.name === "A")),
    "raid excerpt leaves a place with an omitted assumption road unverified");
  const simulation = new Simulation(world.style);
  simulation.refit(world.bounds, world.nodes, world.ids, 420, 320);
  const view = projection(simulation.camera, 420, 320);
  renderer.draw(view, 0, true);
  const id = raid.quests[0].id;
  const [x, y] = project(world.nodes[id], view);
  check(renderer.pick(view, Math.floor(x), Math.floor(y)) === id, "raid scaffolding can be picked");
  renderer.gl.getExtension("WEBGL_lose_context")?.loseContext();
}

export function checkAtlasVectors(atlas, fixture, scenes, check) {
  const { regions, roads } = atlasLayout(atlas, ...fixture.viewport);
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  check(same(regions.map(r => [r.id, r.median_rank, r.places, r.area]), fixture.regions), "atlas regions");
  check(same(roads.map(r => [r.a, r.b, r.count, r.playable]), fixture.roads), "atlas gateway roads and pins");
  check(regions[1].y < regions[2].y && regions[2].y < regions[0].y &&
    regions[2].size > regions[1].size && regions[1].size > regions[0].size, "rank heights and logarithmic region sizes");
  check(Math.abs(roads[2].width - (2 + 3 * Math.log2(45))) < 1e-9 && roads[0].width === 5,
    "logarithmic gateway road widths");

  const direct = fixture.directGate;
  const placed = gatewayScene({ nodes: direct.nodes }, "ivt", { gates: new Map([["ivt", [direct.gate]]]) }).nodes.at(-1);
  check(same(position(placed), direct.position) && placed.kind === "class" && placeShape(placed) === "prism",
    "gate stands at its direct users' mean, retaining Lean kind");
  const vector = fixture.liveGate, worlds = {};
  const kinds = new Map();
  for (const id of ["ivt", "reciprocity"]) {
    const world = new World(gatewayScene(scenes.get(id), id, atlas, kinds));
    const gate = world.nodes.at(-1);
    worlds[id] = { world, gate };
    check(gate.name === vector.name && gate.rank === vector.rank &&
      position(gate).every((value, i) => Math.abs(value - vector[id][i]) < 1e-8), id + " gate from committed atlas");
    check(world.visible(world.nodes.length - 1) && gate.gateway.destination === atlas.regions.get(gate.gateway.to).label,
      id + " gate is visible and names its destination");
  }
  for (const id of ["ivt", "reciprocity"]) {
    const start = worlds[id], end = worlds[start.gate.gateway.to];
    const center = position(start.gate).map((value, i) => value + [7, -4, 5][i]);
    const span = start.world.bounds.span;
    for (const mode of ["orbit", "roam"]) {
      const camera = { mode, center, span, zoom: 1.7, yaw: 0.36, pitch: -0.22,
        eye: [center[0], center[1], center[2] - span * 0.7] };
      const point = project(start.gate, projection(camera, ...fixture.viewport));
      const aligned = gatewayCamera(camera, start.gate, end.gate, end.world.bounds.span,
        fixture.resizedViewport, point, fixture.viewportOffset);
      const other = project(end.gate, projection(aligned, ...fixture.resizedViewport));
      check(other && Math.hypot(...other.map((value, i) => value + fixture.viewportOffset[i] - point[i])) <= 1,
        `${id} ${mode} gate drift through a viewport change is at most 1 px`);
    }
  }
  let trail = [{ world: "ivt" }];
  const hops = [trail.map(entry => entry.world)];
  const key = worlds.ivt.gate.gateway.key;
  trail = gatewayRoute(trail, "reciprocity", key);
  hops.push(trail.map(entry => entry.world));
  trail = gatewayRoute(trail, "ivt", key);
  hops.push(trail.map(entry => entry.world));
  trail = gatewayRoute(trail, "reciprocity", key, true);
  hops.push(trail.map(entry => entry.world));
  check(same(hops, fixture.trail) && trail.at(-1).gate === worlds.reciprocity.gate.gateway.key,
    "two hops then Back retain the earlier gateway and breadcrumb trail");
  const url = atlasURL("https://example.invalid/web/world3d/?atlas&benchmark", trail.at(-1).world,
    placeAddress(worlds.reciprocity.gate));
  check(url.searchParams.get("scene") === "reciprocity" && !url.searchParams.has("atlas") &&
    new URLSearchParams(url.hash.slice(1)).get("p") === placeAddress(worlds.reciprocity.gate), "gateway reload address");
}

// Roads in view are never pushed out by preview points (28.11: zooming in made roads vanish once a preview loaded).
// A world in the middle with a preview far larger than the point budget, 300 roads crossing the view with both ends
// off-screen, and small budgets: every road in view stays, the points stop at their own budget.
export function checkAtlasRoadBudget(check) {
  const catalogue = [{ id: "middle", position: { x: 0, y: 0 }, places: 2 ** 12, source: true }];
  const roads = [];
  for (let i = 0; i < 150; i++) {
    for (const side of ["west", "north"]) {
      const a = `${side}${i}a`, b = `${side}${i}b`, t = (i - 75) / 1000;
      catalogue.push({ id: a, position: side === "west" ? { x: -2, y: t } : { x: t, y: -2 }, places: 1 },
        { id: b, position: side === "west" ? { x: 2, y: t } : { x: t, y: 2 }, places: 1 });
      roads.push({ a, b, count: 1, gateways: [] });
    }
  }
  const frame = new AtlasFrame({ catalogue, roads }, 400, 64);
  const middle = frame.byId.get("middle");
  const places = Array.from({ length: 5000 }, (_, i) => ({ x: (i % 71) / 71 - 0.5, y: Math.floor(i / 71) / 71 - 0.5 }));
  for (const point of places) point.owner = middle;
  const previews = new Map([["middle", { places, districts: places.slice(0, 500) }]]);
  for (const scale of [1, 2, 4, 8, 16]) {
    frame.update(800, 600, 0, 0, scale, previews);
    frame.update(800, 600, 0, 0, scale, previews);     // the level of detail settles, as it does over frames
    const kept = frame.items.slice(0, frame.count), bleed = 2 / scale;
    const inView = frame.roads.filter(({ from }) => from.x === -2000 ?
      Math.abs(from.y) <= 300 / scale + bleed : Math.abs(from.x) <= 400 / scale + bleed).length;
    const roadsKept = kept.filter(item => item.road).length, points = kept.filter(item => item.owner).length;
    check(inView > 0 && roadsKept === inView, `atlas keeps all ${inView} roads in view at zoom ${scale} (kept ${roadsKept})`);
    check(kept.some(item => item.region?.id === "middle"), `atlas keeps the middle world at zoom ${scale}`);
    check(middle.level ? points === 64 : points === 0, `preview points stop at their own budget at zoom ${scale}`);
    check(frame.count <= 400 + 64, `atlas frame stays within its budgets at zoom ${scale}`);
  }
}

export async function checkLargeAtlasVectors(atlas, fixture, check, loadFixture) {
  const { viewport, query, unmapped, route, gatewayNames, fixtureRoots } = fixture;
  check(atlas.catalogue.length === fixture.catalogueCount, "every catalogue title is indexed");
  check(searchWorlds(atlas, query[0])[0]?.id === query[1], "case-insensitive catalogue title search");
  check(searchWorlds(atlas, unmapped[0]).some(region => region.id === unmapped[1] && !region.source),
    "search includes entries without mapped places");

  const addresses = new Map();
  for (const [id, gates] of atlas.gates) addresses.set(id, new Set(gates.map(gate => gate.key)));
  check(atlas.roads.length === fixture.roadCount && atlas.roads.every(({ a, b, gateways }) =>
    gateways.every(gate => atlas.gates.get(a).some(candidate =>
      candidate.to === b && candidate.name === gate.name && addresses.get(b).has(candidate.key)))),
  "every computed pair has bidirectional travel");

  for (const [level, distance, expected] of fixture.lod) {
    check(atlasLOD(level, distance) === expected, `atlas LOD ${level} at ${distance}`);
  }
  for (const [ax, ay, bx, by, expected] of fixture.roadsInView) {
    check(atlasRoadInView(ax, ay, bx, by, -1, -1, 1, 1) === expected, `atlas frustum road ${ax},${ay}–${bx},${by}`);
  }

  const frame = new AtlasFrame(atlas), [width, height] = viewport;
  const scale = Math.min(width / frame.mapWidth, height / frame.mapHeight);
  frame.update(width, height, frame.centerX, frame.centerY, scale);
  check(frame.regions.length === fixture.positionedCount &&
    frame.items.slice(0, frame.count).filter(item => item.region).length === fixture.positionedCount,
  "overview draws every positioned world");
  check(frame.nearby.every(item => !item), "overview makes no scene requests");
  const small = new AtlasFrame(atlas, 8);
  small.update(width, height, frame.centerX, frame.centerY, scale);
  check(small.count === 8 && small.distances.every((value, i) => value === frame.distances[i]),
    "nearest instances win the fixed budget across regions and roads");

  const synthetic = new AtlasFrame({ catalogue: [
    { id: "center", position: { x: 0, y: 0 }, places: 1, source: true },
    { id: "outside", position: { x: 0.08, y: 0 }, places: 1 },
    { id: "corner", position: { x: 0.048, y: 0.048 }, places: 1 },
  ], roads: [] });
  synthetic.update(100, 100, 0, 0, 1);
  check(synthetic.count === 1 && synthetic.items[0].region.id === "center",
    "orthographic frustum and draw distance remove the outside and corner regions");
  checkAtlasRoadBudget(check);

  const fetches = [];
  const cache = new SceneCache(2, async id => {
    fetches.push(id);
    if (id === "error" && fetches.filter(key => key === id).length === 1) throw new Error("Fixture missing");
    return { id };
  });
  const first = cache.get(fixture.cacheOrder[0]);
  check(first === cache.get(fixture.cacheOrder[0]), "in-flight scene requests coalesce");
  for (const id of fixture.cacheOrder) await cache.get(id);
  check(fetches.join() === fixture.cacheFetches.join() && cache.ready.size === 2 && !cache.peek("a"),
    "scene cache refreshes recency and evicts the least recently used");
  await cache.get("error").then(
    () => check(false, "failed scene load must reject"),
    () => check(!cache.peek("error"), "failed scene loads leave no cache entry"));
  check((await cache.get("error")).id === "error", "scene load can retry after failure");

  const load = loadFixture ?? (async id => {
    const root = fixtureRoots[id];
    return markStatement({ root, nodes: [
      { name: root, rank: 1, x: 0, y: 1.5, z: 0.6, role: "top" },
      { name: "Fixture.base", rank: 0, x: 0, y: 0, z: 0, role: "result" },
    ], edges: [[0, 1, 1]] }, atlas.regions.get(id).statement);
  });
  const loaded = new SceneCache(2, load);
  const kinds = new Map();
  let trail = [{ world: route[0] }];
  let world = new World(gatewayScene(await loaded.get(route[0]), route[0], atlas, kinds));
  for (let i = 0; i < gatewayNames.length; i++) {
    const destination = route[i + 1];
    const from = world.nodes.find(node => node.gateway?.to === destination && node.name === gatewayNames[i]);
    check(!!from, `depart ${route[i]} by its computed gateway`);
    const key = from.gateway.key;
    world = new World(gatewayScene(await loaded.get(destination), destination, atlas, kinds));
    const to = world.nodes.find(node => node.gateway?.key === key);
    check(to?.gateway.to === route[i] && position(to).every(Number.isFinite), `matching arrival through ${destination}`);
    trail = gatewayRoute(trail, destination, key);
    const camera = { mode: "orbit", yaw: 0.35, pitch: 0.04, zoom: 1, span: 5, center: position(from), eye: position(from) };
    const point = [width / 2, height / 2];
    const next = gatewayCamera(camera, from, to, world.bounds.span, viewport, point);
    check(project(to, projection(next, width, height)).every((value, j) => Math.abs(value - point[j]) < 1e-7),
      "fold-in keeps the gateway in place");
    const url = atlasURL("https://example.invalid/web/world3d/?atlas", destination, placeAddress(to));
    check(url.searchParams.get("scene") === destination &&
      new URLSearchParams(url.hash.slice(1)).get("p") === placeAddress(to), "arrival is addressable");
  }
  const back = gatewayRoute(trail, route.at(-2), trail.at(-1).gate, true);
  check(back.map(entry => entry.world).join() === route.slice(0, -1).join(), "Back preserves the earlier gateway trail");

  const previews = new Map();
  for (const id of Object.keys(fixtureRoots)) {
    const region = atlas.regions.get(id), scene = await loaded.get(id);
    check(scene.root === fixtureRoots[id], `fixture came from manifest scene for ${id}`);
    if (region.statement) {
      const marks = new World(scene).fogMarks;
      check(marks.length === 1 && scene.nodes[marks[0].id].name === region.statement && marks[0].density === 3,
        `only the statement summit carries its proof fog in ${id}`);
    }
    const item = frame.byId.get(id);
    const preview = atlasImpostors(scene);
    for (const point of preview.districts) point.owner = item;
    for (const point of preview.places) point.owner = item;
    previews.set(id, preview);
  }
  const item = frame.byId.get(route[0]), preview = previews.get(route[0]);
  frame.update(width, height, item.x, item.y, 2.2, previews, route[1]);
  check(frame.nearby[0]?.region.id === route[1], "a title search takes precedence at overlapping atlas coordinates");
  check(item.level === 1 && frame.items.slice(0, frame.count).some(value => preview.districts.includes(value)),
    "middle atlas displays district impostors");
  frame.update(width, height, item.x, item.y, 8, previews);
  check(item.level === 2 && frame.items.slice(0, frame.count).some(value => preview.places.includes(value)),
    "near atlas displays places from the loaded scene");

  let peak = 0;
  const start = performance.now();
  for (let i = 0; i < fixture.replayFrames; i++) {
    const t = i / 30;
    frame.update(width, height, frame.centerX + 260 * Math.sin(t), frame.centerY + 210 * Math.cos(t * 0.6),
      scale * (1 + 7 * (1 + Math.sin(t * 0.35))), previews);
    peak = Math.max(peak, frame.count);
  }
  const ms = performance.now() - start;
  check(peak <= ATLAS_BUDGET + ATLAS_POINT_BUDGET, "atlas camera replay holds its fixed instance budgets");
  return { ms, peak };
}

export async function selfTest(atlas) {
  const large = atlas?.catalogue ? atlas : await loadAtlas();
  atlas = large.legacy ?? await loadLegacyAtlas();
  const response = await fetch(new URL("./test_vectors_world3d.json", import.meta.url));
  if (!response.ok) throw new Error(`test vectors returned ${response.status}`);
  const { cases, raid, placeTexts, focus, layout, fog, districtLabels, composition, atlas: atlasFixture, largeAtlas } = await response.json();
  const scenes = new Map(), gatewayKinds = new Map();
  let checks = 0;
  const check = (passes, description) => {
    if (!passes) throw new Error(description);
    checks++;
  };
  checkFocusVectors(focus, check);
  checkFogVectors(fog, check);
  checkLayoutVectors(layout, check);
  for (const fixture of cases) {
    const scene = await loadScene(fixture.scene);
    scenes.set(fixture.scene, scene);
    const world = new World(scene);

    checkCompositionVectors(world, composition, fixture.scene, check);
    check(JSON.stringify([...world.layouts.keys()]) === JSON.stringify(layout.order) && !world.layoutFallbacks.size,
      `${fixture.scene} has all layouts and complete coordinates`);
    const [w, h] = fixture.viewport;
    const canvas = document.createElement("canvas");
    const renderer = new Renderer(canvas, world);
    renderer.resize(w, h, 1);
    renderer.setRealm(world);
    const views = fixture.cameras.map(camera => projection(camera, w, h));
    const byName = name => world.nodes.findIndex(n => n.name === name);
    renderer.setFlow(world.litRoads(byName(fixture.realm.name)));
    let uploads = 0;
    const gl = renderer.gl;
    const { bufferData, bufferSubData } = gl;
    gl.bufferData = (...args) => { uploads++; return bufferData.apply(gl, args); };
    gl.bufferSubData = (...args) => { uploads++; return bufferSubData.apply(gl, args); };
    try {
      renderer.draw(views[0], 0, true);
      renderer.draw(views[0], 1 / 30, true);
      check(uploads === 0, `${fixture.scene} stationary frames uploaded buffer data`);
      check(!renderer.proofMarkProgram && renderer.proofMarkCount === 0, `${fixture.scene} drew no proof marks`);
    } finally {
      gl.bufferData = bufferData;
      gl.bufferSubData = bufferSubData;
    }
    for (const item of fixture.phase) {
      const road = world.roads.find(r => r.p === byName(item.from) && r.q === byName(item.to));
      const samples = views.map(view => renderer.shaderPhase(view, item.time, road, item.t));
      check(samples.every(value => Math.abs(value - item.expected) < 0.0002) && samples[0] === samples[1] &&
        Math.abs(phase(item.time, road, world.speed, world.streak, item.t) - item.expected) < 0.0001,
      `${fixture.scene} phase ${item.from} → ${item.to} at ${item.time}`);
    }
    for (const { name, point } of fixture.projection) {
      const p = project(world.nodes[byName(name)], views[0]);
      check(p && Math.hypot(p[0] - point[0], p[1] - point[1]) <= 0.5, `${fixture.scene} projection ${name}`);
    }
    for (const { point, id } of fixture.picking) {
      check(renderer.pick(views[0], ...point) === id, `${fixture.scene} picking ${point.join(", ")}`);
    }
    const { name, point, count, rootCount } = fixture.realm;
    const picked = renderer.pick(views[0], ...point);
    check(picked === byName(name) && world.enter(picked) && world.ids.length === count, `${fixture.scene} realm ${name}`);
    check(world.back() && world.ids.length === rootCount && world.stack.length === 1, `${fixture.scene} realm back`);
    if (fixture.addresses) checkPlaceVectors(world, fixture.addresses, check);
    const withGates = new World(gatewayScene(scene, fixture.scene, atlas, gatewayKinds));
    renderer.setRealm(withGates);
    const id = withGates.nodes.length - 1, gate = withGates.nodes[id];
    const gateView = projection({ ...fixture.cameras[0], mode: "orbit", center: position(gate),
      span: withGates.bounds.span }, w, h);
    renderer.draw(gateView, 0, false, { id, opacity: 1 });
    check(gate.gateway && renderer.pick(gateView, w / 2, h / 2) === id && gl.getError() === gl.NO_ERROR,
      fixture.scene + " gate picking and fold rendering");
    for (const mode of layout.order) {
      renderer.switchLayout(mode, 0, true);
      renderer.draw(gateView, 0, true);
      check(renderer.pick(gateView, w / 2, h / 2) === id && gl.getError() === gl.NO_ERROR,
        `${fixture.scene} ${mode} draw and gateway picking`);
    }
    checkCompositionDraws(renderer, withGates, fixture, check);
    renderer.gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
  checkDistrictLabelVectors(districtLabels, cases, scenes, check);
  checkAtlasVectors(atlas, atlasFixture, scenes, check);
  await checkLargeAtlasVectors(large, largeAtlas, check);
  const atlasCanvas = document.createElement("canvas"), atlasSession = new AbortController();
  try {
    const painter = new AtlasRenderer(atlasCanvas, atlasSession.signal), frame = new AtlasFrame(large);
    const [width, height] = largeAtlas.viewport;
    const scale = Math.min(width / frame.mapWidth, height / frame.mapHeight);
    for (const item of frame.regions) item.colour = rgba(item.region.colour);
    painter.theme();
    frame.update(width, height, frame.centerX, frame.centerY, scale);
    painter.draw(frame, width, height, frame.centerX, frame.centerY, scale, 1);
    check(painter.offset / 11 === frame.count && painter.gl.getError() === painter.gl.NO_ERROR,
      "atlas draws roads, discs and statement summits in one instance batch");
    painter.gl.getExtension("WEBGL_lose_context")?.loseContext();
  } finally {
    atlasSession.abort();
  }
  checkRaidVectors(raid, check);
  await checkTextVectors(placeTexts, check);
  return checks;
}

const luminance = rgb => rgb.slice(0, 3).reduce((total, channel, i) => total +
  [0.2126, 0.7152, 0.0722][i] * (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4), 0);
const contrast = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
const themeBackgrounds = ["#f4f1e8", "#15140f"];

export function checkCompositionVectors(world, vectors, name, check) {
  const vector = vectors.worlds[name], composition = world.composition;
  const node = world.nodes.find(n => n.name === vector.place);
  const panel = foundationPanel(composition, node);
  const matches = (pattern, expected) =>
    JSON.stringify(Array.from(panel.matchAll(pattern), match => Number(match[1]))) === JSON.stringify(expected);
  check(matches(/flex-grow:(\d+);/g, vector.shares) &&
    matches(/max="(\d+)"/g, vector.overlaps.map(() => vector.size)) &&
    matches(/ value="(\d+)"/g, vector.overlaps), name + " exact composition and corner bar counts");
  check(panel.includes(vector.firstShare) && panel.includes(vector.firstCorner), name + " exact percentage text");
  check(composition.worldSummary === "This world rests on: " + vector.summary, name + " world closure summary");
  check(!foundationPanel(composition, {}), name + " synthetic nodes have no foundation panel");
  for (const [query, expected] of vectors.queries) {
    const url = new URL("https://example.invalid/" + query);
    url.searchParams.set("layout", "polar");
    url.hash = "p=Result";
    const mode = colourFor(world, url.searchParams.get("colour")), saved = colourURL(url, mode);
    check(mode === expected && saved.searchParams.get("colour") === expected &&
      colourFor(world, saved.searchParams.get("colour")) === expected &&
      saved.searchParams.get("layout") === "polar" && saved.hash === "#p=Result", name + " colour URL " + query);
  }
  check(colourFor({}, "area") === "district", name + " older scenes keep district colours");
  const [min, max] = vector.range;
  check(composition.sizeFraction(min) === 0 && composition.sizeFraction(max) === 1 &&
    Math.abs(composition.sizeFraction(Math.sqrt(min * max)) - 0.5) < 1e-10, name + " logarithmic foundation scale");
  for (const [theme, background] of themeBackgrounds.entries()) {
    const sizes = foundationLegend(composition, "size", !!theme), areas = foundationLegend(composition, "area", !!theme);
    check(Number(sizes[0][2]) === min && Number(sizes.at(-1)[2]) === max &&
      sizes.every((entry, i) => i === 0 || Number(entry[2]) > Number(sizes[i - 1][2])),
      name + " numeric size legend");
    check(JSON.stringify(areas.map(([, , label]) => label)) === JSON.stringify(vector.areas) &&
      new Set(areas.map(([, colour]) => colour)).size === areas.length, name + " present dominant areas");
    const lightness = sizes.map(([, colour]) => luminance(rgba(colour)));
    const bg = luminance(rgba(background));
    check(lightness.every((light, i) => contrast(bg, light) >= 3 &&
      (i === 0 || (theme ? light > lightness[i - 1] : light < lightness[i - 1]))) &&
      areas.every(([, colour]) => contrast(bg, luminance(rgba(colour))) >= 3), name + " palette contrast " + background);
  }
}

function checkCompositionDraws(renderer, world, fixture, check) {
  const { gl } = renderer, w = 320, h = 190;
  renderer.resize(w, h, 1);
  const view = projection(fixture.cameras[0], w, h);
  const pixels = new Uint8Array(w * h * 4);
  for (const background of themeBackgrounds) {
    renderer.background = rgba(background);
    const signatures = new Map([...world.layouts.keys()].map(layout => [layout, new Set()]));
    for (const colour of ["district", "size", "area"]) {
      renderer.setColour(colour);
      for (const layout of world.layouts.keys()) {
        renderer.switchLayout(layout, 0, true);
        renderer.draw(view, 0, false);
        gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
        let signature = 0;
        for (const byte of pixels) signature = Math.imul(signature ^ byte, 16777619);
        signatures.get(layout).add(signature);
        check(gl.getError() === gl.NO_ERROR, `${fixture.scene} ${layout} ${colour} draw on ${background}`);
      }
    }
    for (const [layout, colours] of signatures) {
      check(colours.size === 3, `${fixture.scene} ${layout} three distinct colourings on ${background}`);
    }
  }
}

export function checkDistrictLabelVectors(vectors, cases, scenes, check) {
  for (const { name, boxes, visible } of vectors) {
    const entries = boxes.map(([district, districtSize, left, top, width, height]) =>
      ({ label: { district, districtSize }, left, top, width, height, visible: true }));
    entries.sort((a, b) => districtLabelOrder(a.label, b.label));
    resolveDistrictLabels(entries);
    check(entries.filter(entry => entry.visible).map(entry => entry.label.district).join() === visible.join(), name);
  }
  for (const { scene, viewport, cameras } of cases) {
    const world = new World(scenes.get(scene)), layout = new LayoutTransition(world);
    const labels = world.labels.filter(label => label.districtSize).sort(districtLabelOrder);
    const entries = labels.map(label => ({ label, index: world.layoutIndex(label), point: new Float64Array(3),
      width: label.text.length * 8, height: 18 }));
    const point = new Float64Array(3);
    check(labels.length > 0 && labels.length === world.style.labels.length, `${scene} displays every district candidate`);
    for (const mode of world.layouts.keys()) {
      layout.switchTo(mode, world.layouts.get(mode), 0, true);
      const medoids = world.scene.layouts?.[mode]?.medoids;
      const onMedoid = (node, index, id) => {
        const place = world.nodes[id];
        return ["x", "y", "z"].every((axis, i) => Math.abs(node[axis] + layout.offset(3 * index + i) -
          place[axis] - layout.offset(3 * id + i)) < 0.0001);
      };
      check(world.style.labels.every((label, i) => {
        const id = medoids ? medoids[i] : label.medoid;
        return onMedoid(label, world.layoutIndex(label), id) &&
          (label.anchor === undefined || onMedoid(world.nodes[label.anchor], label.anchor, id));
      }), `${scene} ${mode} labels and anchors are on their medoid places in 3D`);
      for (const [i, camera] of cameras.entries()) {
        const view = projection(camera, ...viewport);
        for (const entry of entries) positionLabel(entry, view, layout);
        const projected = entries.filter(entry => entry.visible);
        resolveDistrictLabels(entries);
        const kept = entries.filter(entry => entry.visible);
        const intersects = (a, b, margin) => Math.min(a.left + a.width, b.left + b.width) >
          Math.max(a.left, b.left) - margin && Math.min(a.top + a.height, b.top + b.height) >
          Math.max(a.top, b.top) - margin;
        check(kept.every((a, j) => kept.slice(j + 1).every(b => !intersects(a, b, 0))) &&
          projected.every(a => a.visible || kept.some(b =>
            districtLabelOrder(b.label, a.label) < 0 && intersects(a, b, 4))),
        `${scene} ${mode} view ${i + 1} has disjoint district labels in priority order`);
        check(kept.every(({ label, index, point: actual }) => {
          const id = medoids ? medoids[world.style.labels.indexOf(label)] : label.medoid;
          return projectLayout(world.nodes[id], view, layout, id, point) &&
            Math.hypot(actual[0] - point[0], actual[1] - point[1]) < 0.001;
        }), `${scene} ${mode} view ${i + 1} projects labels at the selected places`);
      }
      if (mode !== "classic") {
        layout.switchTo("classic", world.layouts.get("classic"), 0, true);
        layout.switchTo(mode, world.layouts.get(mode), 0, false);
        layout.advance(200, false);
        const halfway = index => [0, 1, 2].every(axis => {
          const i = 3 * index + axis;
          return layout.offset(i) === world.layouts.get(mode)[i] / 2;
        });
        check(labels.every(label => halfway(world.layoutIndex(label)) &&
          (label.anchor === undefined || halfway(label.anchor))), `${scene} ${mode} labels and anchors follow the morph`);
        layout.advance(400, false);
      }
    }
  }
}

function checkFogVectors(fixture, check) {
  const scene = { nodes: fixture.map(({ name, fields }, id) =>
    ({ name, x: id * 4, y: 0, z: 0, mx: id * 4 + 10, mz: 0, rank: id, role: "result", ...fields })), edges: [] };
  const world = new World(scene);
  for (const [id, { name, density, dashed }] of fixture.entries()) {
    const mark = world.fogMarks.find(item => item.id === id);
    check((mark?.density || 0) === density && Boolean(mark?.dashed) === dashed, `proof marks at ${name}`);
  }
  const clear = new World({ ...scene, nodes: scene.nodes.map((node, id) =>
    ({ name: node.name, x: node.x, y: node.y, z: node.z, rank: id, role: node.role })) });
  const canvas = document.createElement("canvas"), renderer = new Renderer(canvas, clear);
  renderer.resize(320, 180, 1);
  renderer.setRealm(clear);
  check(!renderer.proofMarkProgram && renderer.proofMarkCount === 0, "clear world creates no proof mark resources");
  renderer.setRealm(world);
  const simulation = new Simulation(world.style);
  simulation.refit(world.bounds, world.nodes, world.ids, 320, 180);
  const view = projection(simulation.sample().camera, 320, 180);
  const gl = renderer.gl;
  const centres = () => world.nodes.map(node => {
    const [x, y] = project(node, view);
    const pixel = new Uint8Array(4);
    gl.readPixels(Math.floor(x), 179 - Math.floor(y), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    return pixel;
  });
  const outlineOnly = world.nodes[fixture.findIndex(v => v.dashed && !v.density)];
  const [outlineX, outlineY] = project(outlineOnly, view);
  const patchWidth = 24, patchX = Math.floor(outlineX) - patchWidth / 2;
  const patchY = 180 - Math.floor(outlineY) - patchWidth / 2;
  const outlinePixels = () => {
    const bytes = new Uint8Array(patchWidth * patchWidth * 4);
    gl.readPixels(patchX, patchY, patchWidth, patchWidth, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
    return bytes;
  };
  const count = renderer.proofMarkCount;
  renderer.proofMarkCount = 0;
  renderer.draw(view, 0, false);
  const unmarked = centres();
  const noOutline = outlinePixels();
  renderer.proofMarkCount = count;
  let drawCalls = 0;
  const draw = renderer.drawProofMarks.bind(renderer);
  renderer.drawProofMarks = current => {
    drawCalls++;
    draw(current);
  };
  renderer.draw(view, 0, false);
  check(drawCalls === 1 && renderer.proofMarkCount === fixture.filter(v => v.density || v.dashed).length,
    "fog and dashed marks share one draw");
  for (const [id, pixel] of centres().entries()) {
    const changed = pixel.some((value, channel) => value !== unmarked[id][channel]);
    check(changed === Boolean(fixture[id].density), `fog at the centre of ${fixture[id].name}`);
  }
  const outlined = outlinePixels(), angles = [];
  for (let i = 0; i < outlined.length; i += 4) {
    if (outlined[i] === noOutline[i]) continue;
    const dx = patchX + (i / 4) % patchWidth + 0.5 - outlineX;
    const dy = patchY + Math.floor(i / 4 / patchWidth) + 0.5 - (180 - outlineY);
    angles.push(((Math.atan2(dy, dx) + Math.PI) / (Math.PI / 4)) % 1);
  }
  check(angles.length > 0 && angles.every(angle => angle < 0.8 || angle > 0.98),
    "outline-only place draws dashes with angular gaps");
  const markProgram = renderer.proofMarkProgram;
  renderer.setRealm(clear);
  renderer.draw(view, 0, false);
  check(drawCalls === 1 && renderer.proofMarkCount === 0, "switching to a clear world stops drawing proof marks");
  renderer.setRealm(world);
  renderer.draw(view, 0, false);
  check(drawCalls === 2 && renderer.proofMarkCount === count && renderer.proofMarkProgram === markProgram,
    "returning to the marked world restores proof marks on the same context");
  renderer.switchLayout("metric", 0, true);
  const camera = simulation.sample().camera;
  const metricView = projection({ ...camera, center: [camera.center[0] + 10, camera.center[1], camera.center[2]] }, 320, 180);
  renderer.draw(metricView, 0, false);
  const metricOutline = outlinePixels();
  check(metricOutline.every((value, index) => value === outlined[index]), "dashed outline follows the metric position");
  check(centres().every((pixel, id) => pixel.some((value, channel) => value !== unmarked[id][channel]) ===
    Boolean(fixture[id].density)), "fog follows the metric positions");
  check(gl.getError() === gl.NO_ERROR, "proof mark draw had no GL errors");
  gl.getExtension("WEBGL_lose_context")?.loseContext();
}

function checkLayoutVectors(fixture, check) {
  const { nodes, edges, labels, viewport, camera } = fixture;
  const alternate = Object.fromEntries(Object.entries(fixture.alternateX).map(([name, x], i) => [
    name, { positions: nodes.flatMap(node => [node.role === "bedrock" ? null : x, node.z]),
      labels: [x, 0], measures: { stress1_scaled: (i + 1) / 10, spearman: (i + 5) / 10 } },
  ]));
  const world = new World({ nodes, edges, style: { labels },
    compass: fixture.compass.map(([area, angle]) => [area, angle]),
    layouts: { ...alternate, metric: { stress: 0.25, spearman: 0.75 } } });
  check(JSON.stringify([...world.layouts.keys()]) === JSON.stringify(fixture.order), "fixed layout order");
  const compass = world.compassFor("compass");
  for (const [i, [, , text, x, z]] of fixture.compass.entries()) {
    const label = compass.labels[i];
    check(label.text === text && label.y === 0 && Math.abs((label.x - compass.x) / compass.radius - x) < 1e-6 &&
      Math.abs((label.z - compass.z) / compass.radius - z) < 1e-6, `ground compass direction for ${text}`);
  }
  for (const [query, expected] of fixture.queries) {
    check(layoutFor(world, new URLSearchParams(query).get("layout")) === expected, "layout URL " + query);
  }
  check(JSON.stringify(world.layoutFallbacks.get("metric")) === JSON.stringify(fixture.fallbacks),
    "legacy metric scene falls back to classic for missing places");
  const legend = layoutInfo(world, "metric");
  check(legend.includes(METRIC_INFO) && legend.includes("Stress (scaled) 0.25 · Spearman 0.75") &&
    !legend.some(line => line.includes("layout only")), "metric legend");
  const renderer = new Renderer(document.createElement("canvas"), world);
  const gl = renderer.gl, layout = renderer.layout;
  renderer.resize(...viewport, 1);
  renderer.setRealm(world);
  const selection = world.selection(0, "needs");
  renderer.setFocus(world.focus(0, "needs", 2), selection);
  renderer.focusAmount = 1;
  const view = projection(camera, ...viewport);
  const point = new Float64Array(3);
  const at = (node, expected) => projectLayout(node, view, layout, world.layoutIndex(node), point) &&
    Math.hypot(point[0] - expected[0], point[1] - expected[1]) < 0.01;
  const pixels = new Uint8Array(4 * 17);
  function hasRoad(x) {
    gl.readPixels(Math.round(x), view.height - 1 - fixture.focusRoadY - 8, 1, 17, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    return pixels.some((byte, i) => i % 4 < 3 && Math.abs(byte - renderer.background[i % 4] * 255) > 4);
  }
  let uploads = 0;
  const { bufferData, bufferSubData, texImage2D } = gl;
  gl.bufferData = (...args) => { uploads++; return bufferData.apply(gl, args); };
  gl.bufferSubData = (...args) => { uploads++; return bufferSubData.apply(gl, args); };
  gl.texImage2D = (...args) => { uploads++; return texImage2D.apply(gl, args); };
  try {
    renderer.draw(view, 0, false);
    check(at(nodes[1], fixture.classic) && hasRoad(fixture.classic[0]), "classic position and selected road");
    renderer.switchLayout("metric", 100, false);
    const center = camera.center.slice();
    const target = project(nodes[0], view);
    layout.advance(300, false);
    renderer.draw(view, 0, false);
    check(at(nodes[1], fixture.halfway) && hasRoad(fixture.halfway[0]), "midpoint position and selected road");
    layout.advance(499, false);
    check(layout.progress < 1, "layout still moving at 399 ms");
    layout.advance(500, false);
    renderer.draw(view, 0, false);
    check(at(nodes[1], fixture.metric) && renderer.pick(view, ...fixture.metric) === 1, "nearest metric place at 400 ms");
    check(at(world.labels[0], fixture.label) && hasRoad(fixture.metric[0]) &&
      !hasRoad(fixture.classic[0]), "metric label and selected road positions");
    center[0] += layout.offset(0);
    center[2] += layout.offset(2);
    const trackedView = projection({ ...camera, center }, ...viewport);
    check(projectLayout(nodes[0], trackedView, layout, 0, point) &&
      Math.hypot(point[0] - target[0], point[1] - target[1]) < 0.01, "orbit camera keeps its target place");
    check(uploads === 1, "one upload across the animated switch");
    renderer.switchLayout("classic", 510, true);
    renderer.draw(view, 0, false);
    check(at(nodes[1], fixture.classic) && uploads === 2, "reduced motion switches immediately with one upload");
    renderer.switchLayout("metric", 600, false);
    layout.advance(800, false);
    renderer.switchLayout("classic", 800, false);
    check(at(nodes[1], fixture.halfway), "reversing a layout switch keeps its current position");
    const sample = nodes[1], id = world.layoutIndex(sample);
    const coordinate = name => name === "classic" ? sample.x : name === "metric" ? sample.mx : fixture.alternateX[name];
    for (const from of fixture.order) for (const to of fixture.order) {
      if (from === to) continue;
      layout.advance(1200, true);
      renderer.switchLayout(from, 1200, true);
      const before = uploads;
      renderer.switchLayout(to, 1200, false);
      layout.advance(1400, false);
      const mid = sample.x + layout.offset(3 * id);
      renderer.draw(view, 0, false);
      layout.advance(1600, false);
      const end = sample.x + layout.offset(3 * id);
      renderer.draw(view, 0, false);
      check(Math.abs(mid - (coordinate(from) + coordinate(to)) / 2) < 1e-6 &&
        Math.abs(end - coordinate(to)) < 1e-6 && uploads === before + 1 && gl.getError() === gl.NO_ERROR,
      `${from} to ${to} interpolates with one upload and no GL errors`);
    }
    const compassView = projection({ ...camera, pitch: -0.8 }, ...viewport);
    const [ringX, ringY] = project(compass.labels[0], compassView);
    const ringPixels = new Uint8Array(5 * 5 * 4);
    for (const mode of fixture.order) {
      renderer.switchLayout(mode, 1600, true);
      renderer.draw(compassView, 0, false);
      gl.readPixels(Math.round(ringX) - 2, viewport[1] - Math.round(ringY) - 2, 5, 5, gl.RGBA, gl.UNSIGNED_BYTE, ringPixels);
      const visible = ringPixels.some((byte, i) => i % 4 < 3 && Math.abs(byte - renderer.background[i % 4] * 255) > 4);
      check(visible === fixture.compassModes.includes(mode), `compass ring visibility in ${mode}`);
      if (alternate[mode]) {
        const { stress1_scaled, spearman } = alternate[mode].measures;
        check(layoutInfo(world, mode).includes(`Stress (scaled) ${stress1_scaled} · Spearman ${spearman}`) &&
          layoutInfo(world, mode).includes(LAYOUT_INFO.get(mode)), `${mode} layout legend`);
      }
    }
    check(gl.getError() === gl.NO_ERROR, "layout draws without GL errors");
  } finally {
    gl.bufferData = bufferData;
    gl.bufferSubData = bufferSubData;
    gl.texImage2D = texImage2D;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
}

function checkFocusVectors(fixture, check) {
  const world = new World({
    nodes: fixture.nodes.map((node, x) => ({ x, y: node.rank, z: 0, ...node })),
    edges: fixture.edges,
  });
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const ids = set => [...set].sort((a, b) => a - b);
  const hover = world.focus(0);
  check(equal(ids(hover.ids), fixture.hover), "focus one step in both directions");
  check(equal(hover.roads.map(road => roadDirection(road, hover)), fixture.directions),
    "focus road directions relative to the place");
  themeBackgrounds.forEach((background, theme) => {
    const bg = luminance(rgba(background)), down = luminance(rgba(FOCUS_ROADS.down[theme]));
    const up = luminance(rgba(FOCUS_ROADS.up[theme]));
    check(contrast(bg, down) >= 3 && contrast(bg, up) >= 3 && down < up &&
      FOCUS_ROADS.down[3] && !FOCUS_ROADS.up[3], "direction lightness, contrast and dash pattern");
  });
  check(hover.roads.every(r => r.a === world.nodes[r.q] && r.b === world.nodes[r.p]),
    "road instance endpoints are ordered foundation to result");
  [1, 2, 3, 0].forEach((depth, i) => check(
    equal(ids(world.focus(0, "needs", depth).ids), fixture.depth[i]), "needs depth " + depth));
  [1, 0].forEach((depth, i) => check(
    equal(ids(world.focus(0, "impact", depth).ids), fixture.impact[i]), "impact depth " + depth));
  const selection = world.selection(0, "needs");
  check(equal(selection.chain, fixture.chain), "longest chain to the ground");
  check(equal(focusLabels(world, world.focus(0, "needs", 0)).map(label => label.text), fixture.labels),
    "focus labels in order of rank distance");
  check(equal(world.nodes.map(kindOf), fixture.kinds), "Lean and legacy kind words");
  check(equal(world.nodes.map(placeShape), fixture.shapes), "Lean and legacy shapes");
  check(focusOpacity(0, 1, 60, false) === 0.5 && focusOpacity(1, 0, 125, false) === 0.5 &&
    focusOpacity(1, 0, 250, false) === 0 && focusOpacity(0, 1, 0, true) === 1 &&
    focusOpacity(1, 0, 0, true) === 0, "focus fade and reduced motion");
  const renderer = new Renderer(document.createElement("canvas"), world);
  renderer.resize(420, 320, 1);
  renderer.setRealm(world);
  renderer.setFocus(world.focus(0, "needs", 1), selection, { id: 5, direction: "up" });
  check(renderer.focusRoads[2].count === fixture.chain.length - 1, "all gold chain roads uploaded at depth one");
  check(renderer.focusRoads[4].count === 1, "side-list preview uploads one road outside the selected direction");
  check(renderer.places.prism.vertices === 60 &&
    renderer.places.prism.ids.length === 2, "hexagonal prism mesh and instances");
  const simulation = new Simulation(world.style);
  simulation.refit(world.bounds, world.nodes, world.ids, 420, 320);
  const view = projection(simulation.camera, 420, 320);
  renderer.focusAmount = 1;
  renderer.draw(view, 0, true);
  check(renderer.gl.getError() === renderer.gl.NO_ERROR, "focused draw has no GL errors");
  renderer.gl.getExtension("WEBGL_lose_context")?.loseContext();
}
