// One menu for the workbench's three tools: the Lean editor, the LaTeX notes and the Manim video scene, or all of
// them. Choosing a tool hides the other panes; hidden panes keep their editors and drafts. The choice is kept for this
// browser tab and can come from the address: #/workbench?tool=notes (lean, notes, video or all).
import { el } from "../quest.js";
import { parseRoute, routeHash } from "../routes.js";

export const toolChoices = Object.freeze([
  ["lean", "Lean"], ["notes", "Notes (LaTeX)"], ["video", "Video (Manim)"], ["all", "All"],
]);
const key = "mathrpg:workbench:tool";
const known = id => toolChoices.some(([value]) => value === id);
let menus = 0;

// The workbench route in the address bar, or null (the tools drawer beside the map has no say in the address).
function workbenchRoute() {
  try {
    const route = parseRoute(globalThis.location?.hash ?? "");
    return route?.name === "workbench" || route?.name === "workbenchItem" ? route : null;
  } catch {
    return null;
  }
}

export function readTool() {
  const fromAddress = workbenchRoute()?.query.get("tool");
  if (known(fromAddress)) return fromAddress;
  try {
    const saved = globalThis.sessionStorage?.getItem(key);
    if (known(saved)) return saved;
  } catch { /* no tab storage: show everything */ }
  return "all";
}

function keepTool(tool) {
  try { globalThis.sessionStorage?.setItem(key, tool); } catch { /* kept for this page only */ }
  const route = workbenchRoute();
  if (!route || typeof globalThis.history?.replaceState !== "function") return;
  const query = new URLSearchParams(route.query);
  if (tool === "all") query.delete("tool");
  else query.set("tool", tool);
  // replaceState fires no hashchange, so the screen and its editors stay as they are.
  try { globalThis.history.replaceState(globalThis.history.state, "", routeHash(route.name, route.args, query)); } catch { /* address unchanged */ }
}

// `panes`: { lean: element, notes: element, video: element }. Returns the menu element to place above them.
export function toolMenu(panes) {
  const id = ++menus;
  const menu = el("div", null, { class: "workbench-tools", role: "group", "aria-label": "Workbench tools" });
  const buttons = [];
  for (const [tool, pane] of Object.entries(panes)) {
    pane.classList.add("workbench-tool-pane");
    if (!pane.getAttribute("id")) pane.setAttribute("id", `workbench-${id}-${tool}`);
  }
  for (const [tool, label] of toolChoices) {
    const ids = (tool === "all" ? Object.values(panes) : [panes[tool]]).map(pane => pane.getAttribute("id"));
    const choose = el("button", label, { type: "button", "aria-pressed": "false", "aria-controls": ids.join(" "),
      "data-tool": tool });
    choose.addEventListener("click", () => {
      show(tool);
      keepTool(tool);
    });
    buttons.push([tool, choose]);
    menu.append(choose);
  }
  function show(tool) {
    for (const [name, pane] of Object.entries(panes)) pane.hidden = tool !== "all" && tool !== name;
    for (const [name, choose] of buttons) choose.setAttribute("aria-pressed", String(name === tool));
  }
  show(readTool());
  return { root: menu, show };
}
