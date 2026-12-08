import { routeHash } from "./routes.js";
import { isShowcase, showcasePanel } from "./showcase.js";
import { loadQuest } from "./workbench/provider.js";

const source = new URL("../../topology/flt-quests.json", import.meta.url);

export function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  return node;
}

export const link = (text, href) => el("a", text, { href });

export function linkRaidQuests(panel, world) {
  for (const name of panel.querySelectorAll("ol > li > strong")) {
    name.replaceWith(link(name.textContent, routeHash("quest", { world, name: name.textContent })));
  }
}

export function usePlayStyles() {
  const href = new URL("./workbench/play.css", import.meta.url).href;
  if (!document.getElementById("quest-workbench-style")) {
    document.head.append(el("link", null, { id: "quest-workbench-style", rel: "stylesheet", href }));
  }
}

function section(root, heading, ...nodes) {
  const content = el("section");
  content.append(el(root.dataset?.headingLevel ?? "h2", heading), ...nodes);
  root.append(content);
}

function names(items) {
  if (!items?.length) return el("p", "None listed.");
  const list = el("ul");
  list.append(...items.map(name => el("li", name)));
  return list;
}

function projectLink(text, href) {
  return /^https?:\/\//i.test(href ?? "") ? link(text, href) : el("span", text);
}

// `map: false` leaves out "Show on the map" (the card beside the map, in the raid panel); `level` is the heading
// level of the card's sections.
export function renderQuest(root, args, quest, { map = true, level = "h2" } = {}) {
  root.classList.add("quest-screen");
  if (root.dataset) root.dataset.headingLevel = level;
  const actions = el("nav", null, { "aria-label": "Quest actions", class: "proof-actions" });
  if (args.world === "flt" && map) {
    actions.append(link("Show on the map", routeHash("world", { id: args.world },
      new URLSearchParams({ place: quest.name }))));
  }
  actions.append(link("Open in the workbench", routeHash("workbenchItem", args)));
  root.append(actions);

  if (quest.file) {
    const lines = quest.line_start === quest.line_end ? quest.line_start : `${quest.line_start}–${quest.line_end}`;
    const file = el("p");
    file.append(projectLink(quest.line_start ? `${quest.file}, line ${lines}` : quest.file, quest.project?.file_url));
    root.append(file);
  }
  section(root, "Lean statement", quest.statement_lean ? el("pre", quest.statement_lean) : el("p", "Statement unavailable."));
  if (quest.readable?.round_trip === "ok") section(root, quest.readable.label ?? "Readable statement",
    el("pre", quest.readable.statement));
  if (quest.blueprint) section(root, "Blueprint",
    el("p", [quest.blueprint.title, quest.blueprint.label].filter(Boolean).join(" · ")), el("pre", quest.blueprint.latex));
  if (args.world === "flt") {
    section(root, "May use", names(quest.may_use?.map(item => item.name)));
    const unlocks = quest.unlocks;
    if (unlocks) {
      const facts = el("p", `${unlocks.impact} dependent places` + (unlocks.critical_path_position == null ? "" :
        ` · Critical path position ${unlocks.critical_path_position}`));
      section(root, "Unlocks", facts, names(unlocks.waiting_quests),
        ...(unlocks.next_on_critical_path?.length ? [el("p", "Next on the critical path"),
          names(unlocks.next_on_critical_path)] : []));
    }
  }
  if (quest.project || quest.upstream_note) {
    const project = el("p", null, { class: "proof-actions" });
    if (quest.project?.repository) project.append(projectLink("Project repository", quest.project.repository));
    if (quest.project?.issues_url) project.append(projectLink("Project issues", quest.project.issues_url));
    section(root, "Upstream project", project,
      ...(quest.upstream_note ? [el("p", quest.upstream_note)] : []));
  }
}

export async function showQuest(root, args, { signal, map, level } = {}) {
  usePlayStyles();
  const status = el("p", "Loading quest…", { role: "status" });
  root.append(status);
  try {
    let quest;
    if (args.world === "flt") {
      const response = await fetch(source, { signal });
      if (!response.ok) throw new Error("The FLT quest cards could not be loaded.");
      const data = await response.json();
      const entry = data.quests.find(item => item.name === args.name);
      if (!entry) throw new Error("Quest not found on the FLT board.");
      quest = { upstream_note: data.upstream_note, ...entry };
    } else {
      quest = await loadQuest(args, signal);
    }
    if (signal?.aborted || !root.isConnected) return;
    renderQuest(root, args, quest, { map, level });
    status.remove();
  } catch (error) {
    if (signal?.aborted) return;
    if (isShowcase() && args.world !== "flt") {
      status.remove();
      root.append(showcasePanel("Opening this quest", {
        hint: "Open your own copy of MathRPG with its check provider to view and work on this quest.",
      }));
    } else {
      status.textContent = error.message;
    }
  }
}

// The quest card inside the raid panel beside the map (game-shell.md §2, design step 2): the same card as
// #/quest/<world>/<name>, with its "Open in the workbench" link, a way back to the board, and no "Show on the map"
// (the map is beside it). The headings sit one level below the panel's.
export function showPanelQuest(root, args, { signal, boardHref } = {}) {
  const back = link("Back to the board", boardHref ?? "#/raids");
  back.setAttribute("class", "raid-card-back");
  const title = el("h3", args.name, { tabindex: "-1", class: "raid-card-title" });
  const body = el("div");
  root.replaceChildren(back, title, body);
  return showQuest(body, args, { signal, map: false, level: "h4" });
}
