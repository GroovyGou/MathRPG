const header = `#version 300 es
precision highp float;
precision highp int;
`;

const camera = `
uniform mat3 uAxes;
uniform vec3 uOrigin;
uniform vec2 uScale;
uniform vec2 uSize;
uniform vec2 uDepth;
uniform float uDistance;
uniform vec3 uFog; // apparent-distance scale, fade start, draw distance (0: no fade)
float fogAmount(float z) {
  return uFog.z > 0.0 ? smoothstep(uFog.y, uFog.z, z * uFog.x) : 0.0;
}
vec3 cameraPoint(vec3 p) {
  vec3 v = uAxes * (p - uOrigin);
  v.z += uDistance;
  return v;
}
vec4 clipPoint(vec3 v) {
  float n = uDepth.x, f = uDepth.y;
  return vec4(v.xy * uScale, ((f+n)*v.z-2.0*f*n)/(f-n), v.z);
}
`;

const placeAttributes = `
layout(location=1) in vec3 aPlace;
layout(location=2) in vec4 aColour;
layout(location=3) in vec3 aPlaceStyle; // radius (negative for fixed-size gates), place ID, weight (negative for camera-facing rings)
`;

const placeRadius = `
layout(location=4) in float aFocus;
uniform float uFocus;
uniform float uSpan;
uniform float uFocal;
uniform bool uRoam;
uniform float uOnlyPlace;
bool hiddenPlace() { return uOnlyPlace > 0.0 && aPlaceStyle.y != uOnlyPlace; }
float radius(float z) {
  if (aPlaceStyle.x < 0.0) return -aPlaceStyle.x;
  float k = uRoam ? uSpan / (4.0 * z) : uFocal * uSpan / (min(uSize.x, uSize.y) * z);
  float emphasis = aFocus == 2.0 ? 1.8 : aFocus == 3.0 ? 1.5 : 1.0;
  return aPlaceStyle.x * mix(1.0, emphasis, uFocus) * clamp(k, 0.5, uRoam ? 5.0 : 1.6);
}
vec4 placeColour() {
  if (aPlaceStyle.x < 0.0) return aColour;
  float weight = mix(1.0, aFocus == 0.0 ? 0.15 : 1.0, uFocus);
  return vec4(aColour.rgb, aColour.a * aPlaceStyle.z * weight);
}
`;

export const placeVertex = header + camera + placeAttributes + placeRadius + `
layout(location=0) in vec3 aVertex;
uniform vec4 uRim;
out vec3 vSurface;
flat out vec4 vColour;
void main() {
  if (hiddenPlace()) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  vec3 p = cameraPoint(aPlace);
  float fade = fogAmount(p.z);
  if (fade >= 0.999) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  float z = max(p.z, uDepth.x);
  float scale = radius(z) * z / uFocal;
  vSurface = aVertex;
  vColour = placeColour();
  vColour.a *= 1.0 - fade;
  vec3 offset = aPlaceStyle.z < 0.0 ? aVertex : uAxes * aVertex;
  if (uRim.a > 0.0) {
    offset *= 1.20;
    offset.z += 1.8; // Keep the enlarged silhouette behind the place's filled faces.
  }
  gl_Position = clipPoint(p + offset * scale);
}
`;

export const sphereVertex = header + camera + placeAttributes + placeRadius + `
layout(location=0) in vec2 aOffset;
uniform float uPixelRatio;
flat out vec4 vColour;
flat out vec2 vDepth;
void main() {
  if (hiddenPlace()) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  vec3 p = cameraPoint(aPlace);
  float fade = fogAmount(p.z);
  if (fade >= 0.999) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  float z = max(p.z, uDepth.x);
  float r = radius(z);
  gl_Position = clipPoint(p);
  gl_Position.xy += aOffset;
  gl_PointSize = 2.0 * r * uPixelRatio;
  vColour = placeColour();
  vColour.a *= 1.0 - fade;
  vDepth = vec2(z, r * z / uFocal);
}
`;

export const sphereFragment = header + `
flat in vec4 vColour;
flat in vec2 vDepth;
uniform vec2 uDepth;
uniform vec4 uRim;
out vec4 colour;
void main() {
  vec2 xy = vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y) * 2.0 - 1.0;
  float rr = dot(xy, xy);
  if (rr >= 1.0) discard;
  float nz = sqrt(1.0 - rr);
  float light = 0.78 + 0.22 * max(0.0, dot(vec3(xy, nz), normalize(vec3(-0.4, 0.7, 1.0))));
  float z = max(uDepth.x, vDepth.x - nz * vDepth.y);
  float n = uDepth.x, f = uDepth.y;
  gl_FragDepth = 0.5 + 0.5 * ((f+n)*z - 2.0*f*n)/((f-n)*z);
  colour = vec4(mix(vColour.rgb * light, uRim.rgb, uRim.a * smoothstep(0.69, 0.88, rr)), vColour.a);
}
`;

export const placeFragment = header + `
in vec3 vSurface;
flat in vec4 vColour;
uniform vec4 uRim;
out vec4 colour;
void main() {
  vec3 normal = normalize(cross(dFdx(vSurface), dFdy(vSurface)));
  float light = 0.78 + 0.22 * abs(dot(normal, normalize(vec3(-0.4, 0.8, -0.5))));
  colour = vec4(mix(vColour.rgb * light, uRim.rgb, uRim.a), vColour.a);
}
`;

export const fogVertex = header + camera + `
layout(location=0) in vec2 aCorner;
layout(location=1) in vec3 aPlace;
layout(location=2) in vec3 aMark; // place radius in CSS pixels, density class, dashed outline
uniform float uFocal;
uniform float uSpan;
uniform bool uRoam;
out vec2 vOffset;
flat out vec3 vMark;
flat out float vFade;
void main() {
  vec3 p = cameraPoint(aPlace);
  vFade = 1.0 - fogAmount(p.z);
  if (p.z <= uDepth.x || vFade <= 0.001) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  float k = uRoam ? uSpan / (4.0 * p.z) : uFocal * uSpan / (min(uSize.x, uSize.y) * p.z);
  float size = aMark.x * clamp(k, 0.5, uRoam ? 5.0 : 1.6);
  float outline = 1.8 * size + 2.0;
  float extent = max(outline + 2.0, aMark.y > 0.0 ? 2.5 * size + 10.0 : 0.0);
  vOffset = (2.0 * aCorner - 1.0) * extent;
  vMark = vec3(outline, aMark.y, aMark.z);
  vec2 xy = p.xy + vOffset * p.z / uFocal;
  // Put the billboard in front of its place, preserving its screen position.
  float depth = max(uDepth.x, p.z - 1.9 * size * p.z / uFocal);
  gl_Position = clipPoint(vec3(xy * depth / p.z, depth));
}
`;

export const fogFragment = header + `
in vec2 vOffset;
flat in vec3 vMark;
flat in float vFade;
uniform vec3 uOutline;
out vec4 colour;
void main() {
  float r = length(vOffset);
  float outline = vMark.x;
  if (vMark.z > 0.0 && abs(r - outline) < 0.85 &&
      mod(atan(vOffset.y, vOffset.x) + 3.141593, 0.785398) < 0.49) {
    colour = vec4(uOutline, 0.94 * vFade);
    return;
  }
  float density = vMark.y;
  if (density == 0.0) discard;
  float spread = outline + 3.0 + density;
  float alpha = (1.0 - smoothstep(0.0, spread, r)) * density * 0.20;
  if (alpha <= 0.0) discard;
  colour = vec4(0.58, 0.64, 0.70, alpha * vFade);
}
`;

export const pickVertex = header + camera + placeAttributes + `
layout(location=0) in vec2 aOffset;
uniform float uPickDiameter;
flat out uint vId;
void main() {
  vec3 p = cameraPoint(aPlace);
  if (fogAmount(p.z) >= 0.999) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  gl_Position = clipPoint(p);
  gl_Position.xy += aOffset;
  gl_PointSize = uPickDiameter;
  vId = uint(aPlaceStyle.y);
}
`;

export const pickFragment = header + `
flat in uint vId;
out vec4 colour;
void main() {
  if (length(gl_PointCoord - 0.5) >= 0.5) discard;
  colour = vec4(float(vId & 255u), float((vId >> 8u) & 255u),
    float((vId >> 16u) & 255u), 255.0) / 255.0;
}
`;

export const flowPhase = `
float roadOffset(float time, float speed, vec2 road) {
  return time * speed / road.x + road.y;
}
float roadPhase(float offset, float t, float tail) {
  return mod(offset - t, 1.0 + tail);
}
`;

export const roadVertex = header + camera + flowPhase + `
layout(location=0) in vec3 aUsed;
layout(location=1) in vec3 aUser;
layout(location=2) in vec3 aRoad; // length, seed and whether flow is allowed
layout(location=3) in vec4 aColour;
layout(location=4) in vec2 aCorner;
uniform float uRoadWidth;
uniform bool uFlow;
uniform float uTime;
uniform vec2 uSpeedStreak;
uniform vec4 uTint;
uniform float uOpacity;
out float vT;
out float vAcross;
out float vFade;
flat out vec2 vStreak; // streak head and tail fraction in world coordinates
flat out vec4 vColour;
flat out vec2 vStart;
flat out vec2 vDirection;
void main() {
  vec3 a = cameraPoint(aUsed), b = cameraPoint(aUser);
  float near = uDepth.x * 1.001;
  float t0 = 0.0, t1 = 1.0;
  if (max(a.z, b.z) <= near || (uFlow && aRoad.z == 0.0) || fogAmount(max(near, min(a.z, b.z))) >= 0.999) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  if (a.z < near) t0 = (near - a.z) / (b.z - a.z);
  if (b.z < near) t1 = (near - a.z) / (b.z - a.z);
  vec4 pa = clipPoint(mix(a, b, t0)), pb = clipPoint(mix(a, b, t1));
  vec2 delta = (pb.xy / pb.w - pa.xy / pa.w) * uSize;
  vec2 direction = delta / max(length(delta), 0.0001);
  vec2 normal = vec2(-direction.y, direction.x);
  if (uFlow) {
    float tail = min(0.5, uSpeedStreak.y / aRoad.x);
    vStreak = vec2(roadPhase(roadOffset(uTime, uSpeedStreak.x, aRoad.xy), 0.0, tail), tail);
  }
  bool end = aCorner.x > 0.5;
  float side = aCorner.y * 2.0 - 1.0;
  vec4 p = end ? pb : pa;
  p.xy += normal * side * uRoadWidth * p.w / uSize;
  gl_Position = p;
  vT = end ? t1 : t0;
  vAcross = side;
  vFade = 1.0 - fogAmount(p.w);
  vColour = vec4(mix(aColour.rgb, uTint.rgb, uTint.a), mix(aColour.a, 1.0, uTint.a) * uOpacity);
  vStart = (pa.xy / pa.w * 0.5 + 0.5) * uSize;
  vDirection = direction;
}
`;

export const roadFragment = header + `
in float vT;
in float vAcross;
in float vFade;
flat in vec2 vStreak;
flat in vec4 vColour;
flat in vec2 vStart;
flat in vec2 vDirection;
uniform bool uFlow;
uniform vec2 uDash;
out vec4 colour;
void main() {
  if (uFlow) {
    float tail = vStreak.y;
    // vT lies in [0, 1]. A wrapped distance is at least the tail because
    // the cycle is 1 + tail, so only an unwrapped distance can glow.
    float d = vStreak.x - vT;
    if (d < 0.0 || d >= tail) discard;
    float core = mix(0.18, 1.0, 1.0 - smoothstep(0.25, 0.6, abs(vAcross)));
    colour = vec4(vColour.rgb, vColour.a * core * (1.0 - d / tail));
  } else {
    if (uDash.x > 0.0 &&
        mod(dot(gl_FragCoord.xy - vStart, vDirection), uDash.x + uDash.y) >= uDash.x) discard;
    colour = vColour;
  }
  colour.a *= vFade;
}
`;

// The browser self-test runs the same GLSL phase function used in the road pass.
export const phaseVertex = header + `
void main() {
  gl_Position = vec4(0.0, 0.0, 0.0, 1.0);
  gl_PointSize = 1.0;
}
`;
export const phaseFragment = header + flowPhase + `
uniform float uTime;
uniform float uSpeed;
uniform vec2 uRoad;
uniform float uT;
uniform float uTail;
out vec4 colour;
void main() {
  uint packedPhase = uint(roadPhase(roadOffset(uTime, uSpeed, uRoad), uT, uTail) * 10000.0 + 0.5);
  colour = vec4(float(packedPhase & 255u), float(packedPhase >> 8u), 0.0, 255.0) / 255.0;
}
`;

export const fadeVertex = header + `
void main() {
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
`;

export const flatFragment = header + `
uniform vec4 uColour;
out vec4 colour;
void main() { colour = uColour; }
`;

export const atlasVertex = header + `
layout(location=0) in vec2 aPoint;
uniform vec2 uSize;
void main() {
  gl_Position = vec4(aPoint / uSize * vec2(2.0, -2.0) + vec2(-1.0, 1.0), 0.0, 1.0);
}
`;
