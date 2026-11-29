const defaults = Object.freeze({ theme: "system", reducedMotion: false, quality: "auto", meter: false });
const key = "mathrpg:play";
// How far the 3D views draw before places, roads and names fade into the background.
// The default is not stored, so a save without the setting reads back unchanged.
export const DRAW_DISTANCES = Object.freeze(["near", "medium", "far", "unlimited"]);
export const DEFAULT_DRAW_DISTANCE = "medium";
export const CAMERA_SPEEDS = Object.freeze([0.2, 0.5, 1, 2.5]);

export function drawDistanceOf(settings) {
  return DRAW_DISTANCES.includes(settings?.drawDistance) ? settings.drawDistance : DEFAULT_DRAW_DISTANCE;
}

// World detail: the summit scene alone (fast, the default) or the whole proof, which adds every place a world's top
// stands on, without roads, where the world has a whole-proof file (web/world3d/full.js; today only rh).
export const WORLD_DETAILS = Object.freeze(["summit", "whole"]);
export const DEFAULT_WORLD_DETAIL = "summit";

export function worldDetailOf(settings) {
  return WORLD_DETAILS.includes(settings?.worldDetail) ? settings.worldDetail : DEFAULT_WORLD_DETAIL;
}

export const ATLAS_REGIONS = Object.freeze(["folder", "compass"]);
export const DEFAULT_ATLAS_REGIONS = "folder";
export const ATLAS_ROADS = Object.freeze([0, 1, 2, 3, 4, 6, "all"]);
export const DEFAULT_ATLAS_ROADS = 2;

export function atlasRegionsOf(settings) {
  return ATLAS_REGIONS.includes(settings?.atlasRegions) ? settings.atlasRegions : DEFAULT_ATLAS_REGIONS;
}

export function atlasRoadsOf(settings) {
  return ATLAS_ROADS.includes(settings?.atlasRoads) ? settings.atlasRoads : DEFAULT_ATLAS_ROADS;
}

export function readSave(storage = () => globalThis.localStorage) {
  let data;
  try {
    data = JSON.parse(storage().getItem(key));
  } catch {
    data = null;
  }
  const values = data?.settings;
  const settings = {
    theme: ["system", "light", "dark"].includes(values?.theme) ? values.theme : defaults.theme,
    reducedMotion: values?.reducedMotion === true,
    quality: values?.quality === "1x" ? "1x" : defaults.quality,
    meter: values?.meter === true,
  };
  if (DRAW_DISTANCES.includes(values?.drawDistance) && values.drawDistance !== DEFAULT_DRAW_DISTANCE) {
    settings.drawDistance = values.drawDistance;
  }
  if (worldDetailOf(values) !== DEFAULT_WORLD_DETAIL) settings.worldDetail = worldDetailOf(values);
  // The 3D viewer's switches (legend, gateway rings, What you see panel, camera speed, flat or 3D atlas, Map facts).
  // Like the draw distance, only a value that differs from the default is kept.
  for (const name of ["legend", "gates", "atlas3d", "mapFacts"]) if (values?.[name] === false) settings[name] = false;
  if (atlasRegionsOf(values) !== DEFAULT_ATLAS_REGIONS) settings.atlasRegions = atlasRegionsOf(values);
  if (atlasRoadsOf(values) !== DEFAULT_ATLAS_ROADS) settings.atlasRoads = atlasRoadsOf(values);
  if (typeof values?.infoPanel === "boolean") settings.infoPanel = values.infoPanel;
  if (CAMERA_SPEEDS.includes(values?.cameraSpeed) && values.cameraSpeed !== 1) settings.cameraSpeed = values.cameraSpeed;
  return { settings, last: typeof data?.last === "string" ? data.last : null };
}

export function writeSave(save, storage = () => globalThis.localStorage) {
  try {
    storage().setItem(key, JSON.stringify(save));
    return true;
  } catch {
    return false;
  }
}

// Store one changed setting from a screen that does not own the whole save (the 3D viewer).
// Other saved fields, including the last route, are kept as stored.
export function saveSetting(name, value, storage = () => globalThis.localStorage) {
  const save = readSave(storage);
  save.settings[name] = value;
  return writeSave(save, storage);
}

// Start over (game-shell.md §2): what the game keeps of a player's progress in this browser. Settings, workbench drafts,
// the scratch file and the notes page colour are the player's own and stay.
export const PROGRESS_KEYS = Object.freeze(["mathrpg:lessons"]);           // lesson progress (lessons.js)
export const PROGRESS_PREFIXES = Object.freeze(["mathrpg:raid-claim:"]);   // "working on it" marks (world3d/raid.js)

export function isProgressKey(name) {
  return typeof name === "string" && (PROGRESS_KEYS.includes(name) || PROGRESS_PREFIXES.some(p => name.startsWith(p)));
}

// Clear the saved progress: lesson progress, "working on it" marks and the last screen or place (kept in the save
// beside the settings, which stay). Returns false when the browser's storage is not available.
export function clearProgress(storage = () => globalThis.localStorage) {
  try {
    const store = storage();
    const names = [];
    for (let i = 0; i < store.length; i++) names.push(store.key(i));
    for (const name of names) if (isProgressKey(name)) store.removeItem(name);
  } catch {
    return false;
  }
  const save = readSave(storage);
  save.last = null;
  return writeSave(save, storage);
}

// Every setting back to its default; the progress and the last place stay.
export function resetSettings(settings, storage = () => globalThis.localStorage) {
  for (const name of Object.keys(settings)) delete settings[name];
  Object.assign(settings, defaults);
  const save = readSave(storage);
  save.settings = settings;
  return writeSave(save, storage);
}

// A two-step action: the button asks, and only the yes button runs it. `button` opens the question `box` (hidden until
// asked) with its `yes` and `cancel` buttons; Cancel or Esc closes it. Nothing runs without the yes.
export function confirmStep({ button, box, yes, cancel }, run) {
  const ask = open => {
    box.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    (open ? cancel : button).focus();
  };
  button.setAttribute("aria-expanded", "false");
  box.hidden = true;
  button.onclick = () => ask(true);
  cancel.onclick = () => ask(false);
  yes.onclick = () => {
    if (box.hidden) return;
    box.hidden = true;
    button.setAttribute("aria-expanded", "false");
    run();
  };
  box.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    ask(false);
  });
  return ask;
}

export function showSettings(root, settings, change, actions = {}) {
  const form = document.createElement("form");
  form.innerHTML = `
    <label>Theme <select name="theme"><option value="system">System</option><option value="light">Light</option>
    <option value="dark">Dark</option></select></label>
    <label>Drawing quality <select name="quality"><option value="auto">Automatic (up to 1.5×)</option>
    <option value="1x">1× CSS pixels</option></select></label>
    <label>Draw distance <select name="drawDistance"><option value="near">Near</option>
    <option value="medium">Medium</option><option value="far">Far</option>
    <option value="unlimited">Unlimited (no fade)</option></select></label>
    <label>World detail <select name="worldDetail" aria-describedby="world-detail-note">
    <option value="summit">Summit (fast)</option><option value="whole">Whole proof (heavy)</option></select></label>
    <p id="world-detail-note" class="dim">The whole proof adds every place a world's top stands on, without roads.
    Desktop recommended. Today only the Riemann hypothesis has one.</p>
    <label><input name="reducedMotion" type="checkbox"> Reduce motion</label>
    <label><input name="meter" type="checkbox"> Show the frame-rate meter in worlds</label>
    <p role="status"></p>`;
  const status = form.querySelector("[role=status]");
  for (const input of form.querySelectorAll("input, select")) {
    const checkbox = input.type === "checkbox";
    input.onchange = () => {
      settings[input.name] = checkbox ? input.checked : input.value;
      // Like the draw distance, the default world detail is not stored.
      if (input.name === "worldDetail" && input.value === DEFAULT_WORLD_DETAIL) delete settings.worldDetail;
      status.textContent = change() ? "Settings saved." : "Settings apply for this visit.";
    };
  }
  const fill = () => {
    for (const input of form.querySelectorAll("input, select")) {
      if (input.type === "checkbox") input.checked = settings[input.name];
      else input.value = input.name === "drawDistance" ? drawDistanceOf(settings) :
        input.name === "worldDetail" ? worldDetailOf(settings) : settings[input.name];
    }
  };
  fill();
  root.append(form);
  if (actions.startOver) {
    root.append(startOverSection(actions, settings, () => {
      fill();
      status.textContent = change() ? "Settings reset to their defaults." : "Settings reset for this visit.";
    }));
  }
}

// Start over and Reset settings, each behind its own question.
function startOverSection(actions, settings, afterReset) {
  const section = document.createElement("section");
  section.className = "start-over";
  section.setAttribute("aria-labelledby", "start-over-title");
  section.innerHTML = `
    <h2 id="start-over-title">Start over</h2>
    <p class="dim">Start over clears your lesson progress, the last place you were and your “working on it” marks
    on this device, then opens the title screen. Your settings, workbench drafts and scratch work stay.</p>
    <button type="button" id="start-over" aria-controls="start-over-confirm">Start over…</button>
    <div id="start-over-confirm" class="confirm" role="group" aria-labelledby="start-over-question" hidden>
      <p id="start-over-question"><b>Are you sure?</b> Your progress on this device is cleared for good.</p>
      <button type="button" data-answer="yes">Yes, start over</button>
      <button type="button" data-answer="no">Cancel</button>
    </div>
    <p class="dim">Reset settings puts every setting above back to its default. Your progress stays.</p>
    <button type="button" id="reset-settings" aria-controls="reset-settings-confirm">Reset settings…</button>
    <div id="reset-settings-confirm" class="confirm" role="group" aria-labelledby="reset-settings-question" hidden>
      <p id="reset-settings-question"><b>Reset every setting?</b></p>
      <button type="button" data-answer="yes">Yes, reset settings</button>
      <button type="button" data-answer="no">Cancel</button>
    </div>`;
  const parts = id => {
    const box = section.querySelector(`#${id}-confirm`);
    return { button: section.querySelector(`#${id}`), box,
      yes: box.querySelector('[data-answer="yes"]'), cancel: box.querySelector('[data-answer="no"]') };
  };
  confirmStep(parts("start-over"), () => actions.startOver());
  confirmStep(parts("reset-settings"), () => {
    actions.resetSettings?.(settings);
    afterReset();
  });
  return section;
}
