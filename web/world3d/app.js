import { start, showAtlas } from "./renderer.js";
import { atlasURL, loadAtlas } from "./atlas.js";

const markup = `
<header>
  <div class="title-row">
    <div id="title"><strong>World Relief 3D</strong></div>
    <div id="view-toggles" role="group" aria-label="View and key">
      <div id="view-control">
        <button id="view-button" aria-expanded="false" aria-controls="view-menu" title="Camera, layout, colours and roads">View</button>
        <div id="view-menu" role="group" aria-label="View">
          <div class="tool-group" id="camera-group" role="group" aria-label="Camera">
            <span class="group-name" aria-hidden="true">Camera</span>
            <button id="roam" aria-pressed="false" title="Pressed: free roam, W A S D move, Q E down and up. Not pressed: orbit, drag to turn, wheel to zoom. Tab on the map switches too.">Camera: orbit</button>
            <button id="orbit" aria-pressed="true" hidden>orbit</button>
            <label id="speed-control" title="Camera speed. Hold Z for much slower, Shift for faster">Speed
              <select id="speed">
                <option value="0.2">Very slow</option>
                <option value="0.5">Slow</option>
                <option value="1" selected>Normal</option>
                <option value="2.5">Fast</option>
              </select>
            </label>
          </div>
          <div class="tool-group" id="map-group" role="group" aria-label="Map">
            <span class="group-name" aria-hidden="true">Map</span>
            <label id="layout-control">Layout
              <select id="layout"></select>
            </label>
            <label id="colour-control">Colour by
              <select id="colour">
                <option value="district">District</option>
                <option value="size">Foundation size</option>
                <option value="area">Dominant area</option>
              </select>
            </label>
            <button id="flow" aria-pressed="true" title="Animate the roads from foundation to result">Road flow</button>
            <button id="gates-toggle" aria-pressed="true" aria-keyshortcuts="G" title="Show or hide gateway rings (G)" hidden>Gates</button>
            <button id="whole-toggle" aria-pressed="false" title="World detail: add every place the top stands on, without roads. A large download; it asks before loading. Also in Settings." hidden>Whole proof</button>
          </div>
          <div class="tool-group" id="show-group" role="group" aria-label="Show">
            <span class="group-name" aria-hidden="true">Show</span>
            <button id="facts-toggle" aria-pressed="true" aria-controls="map-facts" title="Show or hide Map facts: what height, left-right and colour mean in this view, and the frame rate">Map facts</button>
          </div>
        </div>
      </div>
      <button id="legend-toggle" aria-pressed="true" aria-keyshortcuts="L" aria-controls="legend-block" title="Show or hide the key (L)">Key</button>
      <button id="info-toggle" aria-pressed="true" aria-keyshortcuts="L I" aria-controls="info" title="Show or hide the key: what the shapes and colours mean and what this world shows (L or I)">Key</button>
    </div>
  </div>
  <p id="status" role="status">Loading scene…</p>
  <p id="benchmark" hidden><span id="benchmark-rate"></span><span id="profile-summary" hidden></span></p>
  <div id="address-note" role="status"></div>
</header>
<div class="toolbar" aria-label="World controls">
  <div class="tool-group" role="group" aria-label="Where you are">
    <button id="back" aria-keyshortcuts="Backspace">Back</button>
    <nav id="world-trail" aria-label="Worlds"><button id="atlas-button" aria-keyshortcuts="M">Atlas</button><span id="world-path"></span></nav>
    <nav id="crumbs" aria-label="Places entered"></nav>
    <form id="place-search" role="search">
      <input type="search" placeholder="Find a place" aria-label="Find a place" autocomplete="off"
        role="combobox" aria-autocomplete="list" aria-controls="place-results" aria-expanded="false">
      <ul id="place-results" role="listbox" aria-label="Places" hidden></ul>
      <output hidden>No matching places.</output>
    </form>
  </div>
  <div class="tool-group" id="place-group" role="group" aria-label="Places">
    <select id="places" aria-label="Place in view"></select>
    <span id="place-actions" role="group" aria-label="Chosen place" hidden>
      <button id="enter">enter place</button><button id="inspect">select place</button>
      <span id="depth" role="group" aria-label="Selection depth" title="How many steps of the selection to show (keys 1, 2, 3, 0)" hidden>
        Depth <output id="depth-value">—</output>
        <button data-depth="1" disabled>1</button><button data-depth="2" disabled>2</button>
        <button data-depth="3" disabled>3</button><button data-depth="0" aria-label="0, all depths" disabled>0</button>
      </span>
    </span>
  </div>
</div>
<main>
  <section id="atlas-screen" aria-label="Atlas of worlds" hidden>
    <div id="atlas-body">
      <div id="atlas-column">
        <div id="atlas-map"></div>
        <p id="atlas-details" class="dim" aria-live="polite">Hover or focus a road to see its gateways.</p>
      </div>
      <aside id="atlas-about" aria-labelledby="atlas-about-title">
        <h2 id="atlas-about-title">What the atlas shows</h2>
        <p>Each disc is a <b>world</b>: a well-known result of mathematics together with every definition and
          theorem of Mathlib it stands on, as Lean checked them.</p>
        <p><b>Disc size</b> grows with the number of places in the world. <b>Colour</b> shows its dominant area of
          mathematics. Worlds that stand on similar foundations lie close together.</p>
        <p><b>Islands</b> group the worlds into regions: by the Mathlib folder of each world's own statement, or by
          the Mathlib group most of its places come from (the Regions menu).</p>
        <p><b>Height</b>, in 3D: a disc stands at the rank of its own statement in Mathlib, so deep results stand
          tall. 2D is the flat map seen from above.</p>
        <p><b>Roads</b> join worlds that share declarations. Each shared declaration is a <b>gateway</b>: inside a
          world, its ring takes you through to the same declaration in the other world. The map shows each world's
          strongest roads; select a world to see all of its roads.</p>
        <p><b>Fog</b> on a disc marks a statement whose proof is not in Mathlib at this pin.</p>
        <h3>Moving</h3>
        <ul>
          <li>Drag or arrow keys to pan; wheel or + and − to zoom.</li>
          <li>3D raises each disc to its height; the draw distance (3D only) dims far discs and fades their names
            and roads.</li>
          <li>Click a world to select it; double-click, Enter or Enter world to go in. Inside, M brings you back.</li>
        </ul>
        <p class="dim">The map is a picture of dependencies, not a proof. The Lean kernel decides what is proved.</p>
      </aside>
    </div>
  </section>
  <section id="map-facts" class="map-facts" aria-labelledby="map-facts-title" aria-live="off">
    <div class="map-facts-head">
      <h2 id="map-facts-title"><button type="button" id="map-facts-fold" aria-expanded="true" aria-controls="map-facts-body">Map facts</button></h2>
      <span id="map-facts-fps" aria-hidden="true" title="Frames per second"></span>
    </div>
    <div id="map-facts-body">
      <p id="map-facts-name"></p>
      <dl id="map-facts-list"></dl>
      <button type="button" id="map-facts-key"></button>
    </div>
  </section>
  <div id="compass-labels" aria-hidden="true"></div>
  <div id="labels" aria-hidden="true"></div>
  <section class="panel" id="raid" aria-labelledby="raid-title" hidden>
    <div class="raid-head">
      <h2 id="raid-title" tabindex="-1">Raid board</h2>
      <button id="raid-close" aria-label="Close the raid board" title="Close the raid board (Esc)" hidden>×</button>
    </div>
    <div id="raid-board">
      <div class="raid-overview"></div>
      <p id="raid-scope" class="dim"></p>
      <p id="raid-summary"></p>
      <h3 class="raid-quests-heading">Quests, most places proved first</h3>
      <ol aria-label="Quests by impact"></ol>
      <p class="dim">Working on a quest is recorded on this device only.</p>
      <div class="raid-path"></div>
    </div>
    <div id="raid-card" hidden></div>
  </section>
  <section class="panel" id="info" aria-labelledby="info-title">
    <h2 id="info-title">Key <button id="info-close" aria-label="Close the key" title="Close (L or I)">×</button></h2>
    <section id="key-legend" aria-labelledby="key-legend-title">
      <h3 id="key-legend-title">What the shapes and colours mean</h3>
      <div id="legend-block">
        <div id="legend" aria-label="Map legend"></div>
        <div id="shape-key" aria-label="Place shapes">
          <span><i class="shape" aria-hidden="true"></i> Definition (cube)</span>
          <span><i class="shape prism" aria-hidden="true"></i> Definition (structure or class)</span>
          <span><i class="shape sphere" aria-hidden="true"></i> Theorem / Counterexample</span>
          <span><i class="shape octahedron" aria-hidden="true"></i> Theorem (peak or chain in older scenes)</span>
          <span><i class="shape slab" aria-hidden="true"></i> Axiom / Bedrock</span>
          <span><i class="shape ring" aria-hidden="true"></i> Conjecture</span>
          <span id="gate-key" hidden>◉ Gateway</span>
        </div>
        <div id="road-key" aria-label="Focus roads">
          <span><i class="down" aria-hidden="true"></i> Stands on</span>
          <span><i aria-hidden="true"></i> Used by</span>
          <span><i class="chain" aria-hidden="true"></i> Longest chain down</span>
        </div>
      </div>
    </section>
    <section id="key-world" aria-labelledby="key-world-title">
    <h3 id="key-world-title">What this world shows</h3>
    <div id="info-tabs" role="tablist" aria-label="What this world shows">
      <button role="tab" id="info-tab-world" aria-controls="info-world" aria-selected="true">This world</button>
      <button role="tab" id="info-tab-layout" aria-controls="info-layout" aria-selected="false" tabindex="-1">Layout</button>
      <button role="tab" id="info-tab-keys" aria-controls="info-keys" aria-selected="false" tabindex="-1">Controls</button>
      <button role="tab" id="info-tab-anatomy" aria-controls="info-anatomy" aria-selected="false" tabindex="-1" title="Which areas the proof uses at which depth, and where each comes in">Proof anatomy</button>
    </div>
    <div id="info-world" role="tabpanel" aria-labelledby="info-tab-world">
      <dl id="world-metrics"></dl>
      <p class="dim">Every place has an address: copy it from the selection panel.</p>
      <div class="dim" id="pixel-cap"></div>
    </div>
    <div id="info-layout" role="tabpanel" aria-labelledby="info-tab-layout" hidden>
      <div id="explanation"></div>
    </div>
    <div id="info-anatomy" role="tabpanel" aria-labelledby="info-tab-anatomy" hidden>
      <div id="anatomy-body"><p class="dim">Loading the proof anatomy…</p></div>
    </div>
    <div id="info-keys" role="tabpanel" aria-labelledby="info-tab-keys" hidden>
      <ul class="dim">
        <li>Tab on the map switches orbit and free roam; Shift+Tab leaves the map</li>
        <li>orbit: drag to turn, wheel to zoom</li>
        <li>free roam: W A S D move, Q E down / up, drag to look, wheel forward / back</li>
        <li>hold Shift to go faster, hold Z to go much slower; Speed in View sets the base</li>
        <li>View holds the camera switch, Speed, Layout, Colour by, Road flow, Gates, Whole proof (where a world has one) and Map facts. Esc closes it</li>
        <li>Map facts, top left of the map: what height, left-right and colour mean in this view, and the frame rate</li>
        <li>click a place to select it, double-click to enter, or use middle button or zoom out to leave a place you entered</li>
        <li>hover a place to focus its direct connections. Road flow moves from foundation to result</li>
        <li>keys 1, 2, 3 or 0 change the selection depth. Esc clears the selection</li>
        <li>L or I this key, G gateway rings, T tools, M atlas, Backspace back</li>
        <li>keyboard: arrow keys look, + and − zoom. Use the place list to hover a place; enter place and select place appear once one is chosen.</li>
      </ul>
    </div>
    </section>
  </section>
  <section class="panel" id="selection" aria-label="Selection" hidden></section>
  <output class="panel" id="profile" aria-label="Frame profile" hidden></output>
  <dialog id="ground" aria-labelledby="ground-title"></dialog>
</main>
<div id="tip" hidden></div>
`;

let active;

// Progressive disclosure (game-shell.md §2, design step 3). Always in sight: the place search and list, View, Key and
// the shell's Tools. View opens a small panel with the camera switch, Speed, Layout, Colour by, Road flow and Gates.
// Key is one panel (#info) with the legend and what this world shows; L and I both open and close it. Enter place,
// select place and the depth buttons appear only once a place is chosen. renderer.js keeps owning every control by
// id (#orbit, #roam, #legend-toggle, #info-toggle …), so its keys and its saved settings work as before.
export function discloseControls(root, { atlas = false, signal } = {}) {
  const $ = id => root.querySelector("#" + id);
  const doc = root.ownerDocument ?? globalThis.document;
  const control = $("view-control"), button = $("view-button"), menu = $("view-menu");
  const info = $("info"), legend = $("legend-block"), legendToggle = $("legend-toggle"), infoToggle = $("info-toggle");
  const watch = (callback, target, options) => {
    const observer = new MutationObserver(callback);
    observer.observe(target, options);
    signal?.addEventListener("abort", () => observer.disconnect(), { once: true });
  };

  if (atlas) {
    // The atlas has no world controls; its key is the legend alone, shown under the title as before.
    control.hidden = true;
    infoToggle.hidden = true;
    root.querySelector(".title-row").after(legend);
    return { ready() {} };
  }
  legendToggle.hidden = true;

  // View: a disclosure button and its panel. Esc or a click elsewhere closes it; Esc returns the focus.
  const isOpen = () => menu.hasAttribute("data-open");
  const syncExpanded = () => button.setAttribute("aria-expanded",
    String(isOpen() || Boolean(menu.querySelector("[data-lesson-target]"))));
  const setOpen = (open, focus = false) => {
    if (open) menu.setAttribute("data-open", "");
    else menu.removeAttribute("data-open");
    syncExpanded();
    if (focus) button.focus();
  };
  setOpen(false);
  button.addEventListener("click", () => setOpen(!isOpen()), { signal });
  control.addEventListener("keydown", event => {
    if (event.key !== "Escape" || !isOpen()) return;
    event.preventDefault();
    event.stopPropagation();   // the map's own Esc clears the selection; here it only closes View
    setOpen(false, true);
  }, { signal });
  doc.addEventListener("pointerdown", event => {
    if (isOpen() && !control.contains(event.target)) setOpen(false);
  }, { capture: true, signal });
  // A lesson step that points inside View shows the panel while it is the step's target (viewer.css).
  watch(syncExpanded, menu, { subtree: true, attributes: true, attributeFilter: ["data-lesson-target"] });
  // While the viewer travels through a gateway its toolbar is inert; View follows it.
  const toolbar = root.querySelector(".toolbar");
  watch(() => { control.inert = Boolean(toolbar.inert); if (control.inert) setOpen(false); }, toolbar,
    { attributes: true, attributeFilter: ["inert"] });

  // One camera switch: #roam is the visible toggle; pressing it while roaming chooses orbit (#orbit stays hidden).
  const roam = $("roam"), orbit = $("orbit");
  menu.addEventListener("click", event => {
    if (event.target.closest?.("#roam") && roam.getAttribute("aria-pressed") === "true") {
      event.stopPropagation();
      orbit.click();
    }
  }, { capture: true, signal });
  const labelCamera = () => {
    const text = roam.getAttribute("aria-pressed") === "true" ? "Camera: free roam" : "Camera: orbit";
    if (roam.textContent !== text) roam.textContent = text;
  };
  labelCamera();
  watch(labelCamera, roam, { attributes: true, attributeFilter: ["aria-pressed"] });

  // Place actions: enter place and select place once the list has a place; depth once a place is selected.
  const places = $("places"), actions = $("place-actions"), depth = $("depth"), selection = $("selection");
  const showActions = () => {
    actions.hidden = places.value === "" && selection.hidden;
    depth.hidden = selection.hidden;
  };
  showActions();
  places.addEventListener("change", showActions, { signal });
  watch(showActions, places, { childList: true });
  watch(showActions, selection, { attributes: true, attributeFilter: ["hidden"] });

  // Key: renderer.js shows the legend (L) and the panel (I) on their own; here they open and close together.
  return {
    ready() {
      const open = !legend.hidden || !info.hidden;
      if (info.hidden === open) infoToggle.click();
      if (legend.hidden === open) legendToggle.click();
      // The last of the two to change leads; the other follows through its own button, so both settings are saved.
      watch(records => {
        const leader = records.map(record => record.target).filter(node => node === info || node === legend).at(-1);
        if (!leader || info.hidden === legend.hidden) return;
        (leader === info ? legendToggle : infoToggle).click();
      }, info, { subtree: true, attributes: true, attributeFilter: ["hidden"] });
    },
  };
}

export function viewerParams(href) {
  const url = new URL(href);
  return {
    atlas: url.searchParams.has("atlas"),
    source: url.searchParams.get("scene") || null,
    params: url.searchParams,
  };
}

export function legacyOptions() {
  const commit = (method, ...args) => {
    window.history[method](...args);
    window.dispatchEvent(new Event("viewer-address-change"));
  };
  return {
    legacy: true,
    getHref: () => location.href,
    history: {
      get state() { return window.history.state; },
      pushState: (...args) => commit("pushState", ...args),
      replaceState: (...args) => commit("replaceState", ...args),
      address: address => address,
    },
    settings: {},
    openWorld: world => location.assign(atlasURL(location.href, world)),
    reload: () => location.reload(),
    encounterHref: address => address,
  };
}

export async function mount(root, options) {
  unmount();
  const session = active = { root, controller: new AbortController() };
  const { signal } = session.controller;
  const address = viewerParams(options.getHref());
  const canvas = options.canvas ?? document.createElement("canvas");
  root.innerHTML = markup;
  // In the game the shell's location trail stands in for Back and Atlas (game-shell.md §2); the buttons stay in the
  // markup, hidden by the shell's style, so Backspace and M keep working. The standalone page keeps them visible.
  if (!options.legacy) for (const id of ["back", "world-trail"]) root.querySelector(`#${id}`).classList.add("game-trail-replaced");
  const disclosure = discloseControls(root, { atlas: address.atlas, signal });
  canvas.removeAttribute("style");
  canvas.id = address.atlas ? "atlas-view" : "view";
  if (address.atlas) {
    canvas.removeAttribute("tabindex");
    canvas.removeAttribute("aria-label");
    canvas.setAttribute("aria-hidden", "true");
    root.querySelector("#atlas-map").prepend(canvas);
  } else {
    canvas.removeAttribute("aria-hidden");
    canvas.setAttribute("aria-label", "3D world. Arrow keys look, plus and minus zoom.");
    canvas.tabIndex = 0;
    root.querySelector("#atlas-screen").after(canvas);
  }
  if (options.gameHref) {
    const link = document.createElement("a");
    link.textContent = "Open in the game";
    const refresh = () => { link.href = options.gameHref(options.getHref()); };
    refresh();
    link.addEventListener("click", refresh);
    window.addEventListener("viewer-address-change", refresh, { signal });
    window.addEventListener("popstate", refresh, { signal });
    window.addEventListener("hashchange", refresh, { signal });
    root.querySelector("header").append(link);
  }
  try {
    let atlas;
    try {
      atlas = await (options.atlasRequest ?? loadAtlas());
    } catch (error) {
      if (address.atlas) throw error;
      console.warn("Atlas unavailable", error);
    }
    if (signal.aborted) return;
    if (address.atlas) {
      showAtlas(root, canvas, atlas, { ...options, signal });
      session.restore = () => true;
    } else {
      session.restore = await start(root, canvas, { ...options, address, atlas, signal });
      if (!signal.aborted) disclosure.ready();
    }
    if (options.fold && !signal.aborted && !options.settings.reducedMotion &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches && canvas.animate) {
      const animation = canvas.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 400, easing: "ease-out" });
      signal.addEventListener("abort", () => animation.cancel(), { once: true });
    }
  } catch (error) {
    if (signal.aborted) return;
    session.controller.abort();
    const status = root.querySelector("#status");
    status.hidden = false;
    status.dataset.state = "fail";
    status.textContent = error.message;
    // A world page missing from this copy (scene.js missingWorld): do not leave the previous map drawn under the note.
    if (error.missingWorld) canvas.style.visibility = "hidden";
    console.error(error);
  }
}

export function update(href) {
  return active?.restore?.(href) ?? false;
}

export function unmount() {
  active?.controller.abort();
  active?.root.replaceChildren();
  active = null;
}
