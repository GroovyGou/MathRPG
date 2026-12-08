import { contributionLines, loadContribution } from "./contribution.js";
import { auditLinesFor, loadAudit } from "../world3d/statement-audit.js";

export const MAX_LINE = 200;
export const MAX_WORDS = 8;
export const MAX_OUTPUT = 300;

export const SCREENS = Object.freeze({
  menu: "#/", atlas: "#/atlas", raids: "#/raids", learn: "#/learn", lessons: "#/lessons",
  encounters: "#/encounters", aphorisms: "#/stories", lab: "#/lab", help: "#/help", mywork: "#/mywork",
  workbench: "#/workbench", journal: "#/journal", settings: "#/settings",
});

export const LAB_TOOLS = Object.freeze({
  aphorism: ["py -3 -I world/aphorism_lab.py --out rank/aphorism-lab.json", "frame invariance of the aphorism cards"],
  contextual: ["py -3 -I world/contextual_lab.py --out rank/aphorism-contextual.json", "the contextual scenario"],
  meme: ["py -3 -I world/meme_lab.py --out rank/meme-lab.json", "memes and harder claims, measured"],
  pack: ["py -3 -I world/aphorism_pack.py", "build the Mathlib pack the Aphorism lab screen reads (rank/aphorism-web)"],
  spec: ["py -3 -I world/aphorism_spec.py run aphorisms/examples/chain-spine-toy.toml", "test your own aphorism (a TOML file) on Mathlib or a toy model"],
  claims: ["py -3 -I tools/claims.py check", "recompute every public claim from its evidence"],
  screens: ["py -3 -I tools/screen_audit.py", "check that every data file reaches a screen, a claim, a tool or a task"],
  audit: ["py -3 -I world/proof_audit.py audit FILE.lean --refs REFS.json", "axioms, sorry and statement checks of a proof"],
  recheck: ["py -3 -I world/recheck.py status", "which leanchecker records still match the built files"],
  heights: ["py -3 -I world/world_heights.py measure", "the Height line of every world"],
  contrib: ["py -3 -I world/contribution.py table --help", "reused vs new places of your own project (docs/contribution-report.md)"],
  rank: ["lake env lean MathRank.lean", "ranks and roads from Lean (needs Lean and Mathlib)"],
  serve: ["py -3 -I tools/serve.py", "play this copy locally"],
  site: ["py -3 -I tools/demo_site.py build --out <empty folder outside the repository>", "build the demo site"],
});

export const DRAW = Object.freeze(["near", "medium", "far", "unlimited"]);
export const ROADS = Object.freeze(["0", "1", "2", "3", "4", "6", "all"]);

export const isConsoleKey = event => event.code === "Backquote" || event.key === "`";

export function words(line) {
  const text = String(line ?? "").slice(0, MAX_LINE).trim();
  return text ? text.split(/\s+/).slice(0, MAX_WORDS) : [];
}

const fold = text => text.normalize("NFKD").replace(/\p{M}/gu, "").replace(/[^\p{L}\p{N}\s]/gu, "")
  .replace(/\s+/g, " ").trim().toLowerCase();

export function matchWorlds(worlds, query) {
  const q = fold(query);
  if (!q) return [];
  const exact = worlds.filter(([id, label]) => fold(id) === q || fold(label) === q);
  if (exact.length) return exact;
  const start = worlds.filter(([, label]) => fold(label).startsWith(q));
  if (start.length) return start;
  return worlds.filter(([id, label]) => fold(label).includes(q) || fold(id).includes(q));
}

const listWorlds = found => found.slice(0, 12).map(([id, label]) => `  ${label} (go ${id})`)
  .concat(found.length > 12 ? [`  … and ${found.length - 12} more; type more of the name.`] : []);

export const commands = Object.freeze({
  help: {
    usage: "help [command]", about: "list the commands, or explain one",
    run([name]) {
      if (name) {
        const command = commands[name.toLowerCase()];
        return command ? [`${command.usage}: ${command.about}.`, ...(command.more ?? [])]
          : [`No such command: ${name}. Type help.`];
      }
      return ["Commands (only these run; nothing else is evaluated):",
        ...Object.values(commands).map(c => `  ${c.usage.padEnd(24)} ${c.about}`)];
    },
  },
  open: {
    usage: "open <screen>", about: "open a screen of the game",
    more: [`Screens: ${Object.keys(SCREENS).join(", ")}.`],
    run([name], ctx) {
      const hash = SCREENS[name?.toLowerCase()];
      if (!hash) return [`Screens: ${Object.keys(SCREENS).join(", ")}.`];
      ctx.navigate(hash);
      return [`Opening ${name.toLowerCase()}.`];
    },
  },
  go: {
    usage: "go <world>", about: "enter a world by its name or id",
    async run(args, ctx) {
      const query = args.join(" ");
      if (!query) return ["Which world? For example: go ivt"];
      const found = matchWorlds(await ctx.worlds(), query);
      if (found.length === 1) {
        ctx.navigate(`#/world/${encodeURIComponent(found[0][0])}`);
        return [`Entering ${found[0][1]}.`];
      }
      return found.length ? ["Several worlds match:", ...listWorlds(found)] : [`No world matches "${query}". Try find.`];
    },
  },
  find: {
    usage: "find <text>", about: "list the worlds whose name contains the text",
    more: ["Inside a world, the search box finds its places."],
    async run(args, ctx) {
      const query = args.join(" ");
      if (!query) return ["Find what? For example: find theorem"];
      const found = matchWorlds(await ctx.worlds(), query);
      return found.length ? [`${found.length} world${found.length === 1 ? "" : "s"}:`, ...listWorlds(found)]
        : [`No world matches "${query}".`];
    },
  },
  back: {
    usage: "back", about: "go back one step",
    run(_, ctx) {
      ctx.back();
      return ["Back."];
    },
  },
  where: {
    usage: "where", about: "say where you are",
    run(_, ctx) { return [ctx.where() || "Menu"]; },
  },
  site: {
    usage: "site", about: "open the website this game belongs to",
    run(_, ctx) {
      const href = ctx.site();
      if (!href) return ["This copy of the game has no website beside it."];
      ctx.leave(href);
      return ["Opening the website."];
    },
  },
  facts: {
    usage: "facts", about: "print the Map facts of the map you are on",
    run(_, ctx) {
      const rows = ctx.facts();
      return rows?.length ? rows.map(([term, text]) => `  ${term}: ${text}`)
        : ["Map facts belong to a map: open the atlas or a world first."];
    },
  },
  anatomy: {
    usage: "anatomy [place]", about: "print the proof anatomy of this world, or of one of its places",
    more: ["It counts the places a top stands on by rank band and folder, and names where each folder comes in.",
      "The Proof anatomy tab in the Key and the place cards show the same."],
    run(args, ctx) {
      const lines = ctx.anatomy?.(args.join(" ") || null);
      return lines?.length ? lines : ["The proof anatomy belongs to a world: open a world first."];
    },
  },
  contribution: {
    usage: "contribution [bands|chain]", about: "print the contribution report of the Riemann hypothesis world",
    more: ["It counts reused places (Mathlib and Core) and the project's own, working or not used by the target,",
      "new definitions and lemmas, the share of new places per rank band, and the load-bearing new places."],
    async run([part], ctx) {
      const which = ["bands", "chain"].includes(part?.toLowerCase()) ? part.toLowerCase() : null;
      try {
        return contributionLines(await (ctx.contribution?.() ?? loadContribution()), which);
      } catch {
        return ["The contribution report is not in this copy of the game (rank/contribution-rh.json)."];
      }
    },
  },
  statement: {
    usage: "statement [place|level|rh]", about: "print the statement audit of a place, of a level such as Π2, or of the Riemann hypothesis formalisation",
    async run(args) { return auditLinesFor(args.join(" "), await loadAudit()); },
  },
  camera: {
    usage: "camera orbit|roam", about: "switch the camera on a world's map",
    run([mode], ctx) {
      if (!["orbit", "roam"].includes(mode)) return ["camera orbit or camera roam"];
      return [ctx.camera(mode) ? `Camera: ${mode === "roam" ? "free roam" : "orbit"}.`
        : "The camera belongs to a world's map: open a world first."];
    },
  },
  draw: {
    usage: "draw <distance>", about: "set the draw distance",
    run([name], ctx) {
      if (!DRAW.includes(name)) return [`draw ${DRAW.join("|")}`];
      return [ctx.draw(name) ? `Draw distance: ${name}.` :
        "The draw distance belongs to a 3D map: open a world, or turn on 3D on the atlas."];
    },
  },
  view: {
    usage: "view 2d|3d", about: "flat or tilted atlas",
    run([name], ctx) {
      if (!["2d", "3d"].includes(name?.toLowerCase())) return ["view 2d or view 3d"];
      return [ctx.view3d(name.toLowerCase() === "3d") ? `Atlas view: ${name.toUpperCase()}.`
        : "This switch belongs to the atlas: open it first."];
    },
  },
  regions: {
    usage: "regions folder|group", about: "group the atlas into islands",
    more: ["folder: the Mathlib folder of each world's own statement. group: the Mathlib group most of its places come from."],
    run([name], ctx) {
      const value = { folder: "folder", group: "compass" }[name?.toLowerCase()];
      if (!value) return ["regions folder or regions group"];
      return [ctx.atlasChoice("Regions", value) ? `Regions: ${name.toLowerCase()}.` :
        "Regions belong to the atlas: open it first."];
    },
  },
  roads: {
    usage: "roads <count>|all", about: "how many roads each world shows on the atlas",
    run([name], ctx) {
      const value = name?.toLowerCase();
      if (!ROADS.includes(value)) return [`roads ${ROADS.join("|")}`];
      return [ctx.atlasChoice("Roads per world", value) ? `Roads: ${value === "all" ? "all" : `${value} per world`}.` :
        "Roads belong to the atlas: open it first."];
    },
  },
  lab: {
    usage: "lab [tool]", about: "print the local command for a lab tool (runs nothing)",
    run([name]) {
      const tool = LAB_TOOLS[name?.toLowerCase()];
      if (tool) return [`Run in your own terminal, in the repository folder (${tool[1]}):`, `  ${tool[0]}`];
      return ["Lab tools run on your machine, not in the browser. Tools:",
        ...Object.entries(LAB_TOOLS).map(([key, [, about]]) => `  lab ${key.padEnd(11)} ${about}`)];
    },
  },
  history: {
    usage: "history", about: "list what you typed in this tab",
    run(_, ctx) {
      const past = ctx.history();
      return past.length ? past.map((line, i) => `  ${i + 1}  ${line}`) : ["Nothing yet."];
    },
  },
  clear: {
    usage: "clear", about: "clear the console",
    run(_, ctx) {
      ctx.clear();
      return [];
    },
  },
});

export async function execute(line, ctx) {
  const [name, ...args] = words(line);
  if (!name) return [];
  const command = Object.hasOwn(commands, name.toLowerCase()) ? commands[name.toLowerCase()] : null;
  if (!command) return [`No such command: ${name}. Type help.`];
  try {
    return (await command.run(args, ctx)).map(String);
  } catch (error) {
    return [`${name}: ${error?.message ?? "failed"}`];
  }
}

export function mountConsole(doc, ctx) {
  const panel = doc.createElement("section");
  panel.className = "game-console";
  panel.hidden = true;
  panel.setAttribute("aria-label", "Console");
  const log = doc.createElement("div");
  log.className = "game-console-log";
  log.setAttribute("role", "log");
  log.setAttribute("aria-live", "polite");
  const form = doc.createElement("form");
  const prompt = doc.createElement("span");
  prompt.textContent = "›";
  prompt.setAttribute("aria-hidden", "true");
  const input = doc.createElement("input");
  input.type = "text";
  input.maxLength = MAX_LINE;
  input.autocomplete = "off";
  input.spellcheck = false;
  input.setAttribute("aria-label", "Console command");
  input.placeholder = "Type help, then Enter. Esc closes.";
  form.append(prompt, input);
  panel.append(log, form);
  doc.body.append(panel);
  const past = [];
  let cursor = 0;
  const write = lines => {
    for (const text of lines) {
      const row = doc.createElement("div");
      row.textContent = text;
      log.append(row);
    }
    while (log.childElementCount > MAX_OUTPUT) log.firstElementChild.remove();
    log.scrollTop = log.scrollHeight;
  };
  const context = { ...ctx, history: () => past.slice(), clear: () => log.replaceChildren() };
  const open = on => {
    panel.hidden = !on;
    if (on) {
      if (!log.childElementCount) write(["MathRPG console. Type help."]);
      input.focus();
    } else if (doc.activeElement === input) input.blur();
  };
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const line = input.value;
    input.value = "";
    if (!line.trim()) return;
    past.push(line.slice(0, MAX_LINE));
    cursor = past.length;
    write([`› ${line.slice(0, MAX_LINE)}`]);
    write(await execute(line, context));
  });
  input.addEventListener("keydown", event => {
    if (event.key === "Escape" || isConsoleKey(event)) {
      event.preventDefault();
      event.stopPropagation();
      open(false);
    } else if (event.key === "ArrowUp" && past.length) {
      event.preventDefault();
      cursor = Math.max(0, cursor - 1);
      input.value = past[cursor];
    } else if (event.key === "ArrowDown" && past.length) {
      event.preventDefault();
      cursor = Math.min(past.length, cursor + 1);
      input.value = past[cursor] ?? "";
    }
  });
  doc.defaultView?.addEventListener("keydown", event => {
    if (!isConsoleKey(event) || event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target?.closest?.("input, select, textarea, [contenteditable], dialog")) return;
    event.preventDefault();
    open(panel.hidden);
  });
  return { open, panel };
}
