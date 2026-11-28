# MathRPG: Army of Truth: what the 3D prototype's renderer lacks (22.11.2026)

A playtest showed that in free roam, walking back with S moved the lights backwards. That had two causes, fixed in `world/topology_viewer.html`:

1. **State depended on the screen.** The light's streak length was measured in screen pixels, and its cycle `u % (1 + tail)` used that length. Walking back shortened the road on screen, the streak grew, the cycle shifted, and the light slid with the camera.
   - Fix: speed and streak length are now world units, fixed at load.
2. **Screen-space interpolation under perspective.** The light was placed by interpolating between the two *projected* ends of the road. Under perspective, the point halfway along a road in 3D is not halfway between its projected ends, and the difference changes as the camera moves.
   - Fix: the light is a 3D point on the road, projected like every vertex.

A test after the fix: the light's fraction along a road is identical before and after walking back, with no errors.

## What is missing at the root

The prototype is a Canvas 2D page that does everything on the CPU, every frame. That was right for a first look. It will not carry the game. The missing pieces:

| Missing | What happens now | What a game renderer does |
|---|---|---|
| **Simulation separate from drawing** | animation state (light phase, walking) was partly computed from what is on screen | world state advances with time only; drawing reads it, never changes it. Rule: *nothing in the world may depend on the camera* |
| **A fixed time step** | movement scales with the frame time (now capped at 30 fps, `dt` at most 0.1 s) | a fixed simulation step (for example 30 Hz) with interpolation for drawing, so motion is identical on every machine |
| **The GPU** | thousands of `arc`, `stroke` and `createLinearGradient` calls per frame on the CPU | WebGL2 (or WebGPU): roads and places as instanced geometry in one buffer, drawn in a few calls |
| **Light as a shader** | each streak is a JavaScript loop with a new gradient | each road carries its length and direction; the fragment shader computes the glow from a uniform `time`. Frame-independent by construction, and cheap for 100,000 roads |
| **Depth** | painter's sort of points only; roads never occlude | a depth buffer: near roads hide far ones; fog and bedrock can be real volumes |
| **Static layers cached** | roads and places are redrawn even when nothing moved | an unchanged scene stays in a buffer; only the light layer animates |
| **Level of detail** | every place drawn at every zoom | far districts as one impostor; places appear as you approach (the realm zoom already gives the levels) |
| **Picking** | nearest projected point within 12 px, scanned over all nodes | an ID buffer (GPU picking) or a spatial index |
| **Text** | canvas text and HTML boxes | signed-distance-field text, or HTML labels only for the few nearest places |

## Recommendation

Keep the Canvas viewer as the reference and the test page. Build the game view on **WebGL2 with no framework** (our dependency rule), or on a small permissive library after its `THIRD_PARTY.md` row. Rendering is in MR-0001's area (Codex), so this should be a separate task, "MR-0003: WebGL renderer for the 3D world", with these acceptance tests:
- no world state depends on the camera (a test like the one above, for lights and walking);
- a fixed time step;
- 60 fps on the Reciprocity world (7,000 places, about 50,000 roads) with flow on;
- the same picture as the Canvas reference at a fixed camera.
