// The scratch workbench: a Lean file, LaTeX notes and an argument scene that work in the browser alone.
// Checking, typesetting and rendering need a check provider; without one (the public demo) the work can be
// downloaded as files. The draft lives in this browser (on the demo site: in memory, for this tab only).
import { el, link } from "../quest.js";
import { routeHash } from "../routes.js";
import { leanBlock, proofEditor } from "./editor.js";
import { argumentEditor, notesPreview, pageToggle, texPage } from "./media.js";
import { scenePreview, sceneSpec } from "./scene.js";
import { notesHTML } from "./tex.js";
import { toolMenu } from "./tools.js";

const key = "mathrpg:scratch:v1";
const button = (label, attrs = {}) => el("button", label, { type: "button", ...attrs });

export const starter = Object.freeze({
  lean: [
    "import Mathlib",
    "",
    "-- A scratch file. Type \\to, \\R or \\forall and press Space for the symbol.",
    "",
    "theorem two_le_four : (2 : ℕ) ≤ 4 := by",
    "  norm_num",
    "",
  ].join("\n"),
  notes: [
    "\\section{Means}",
    "The arithmetic mean of two numbers is never below their geometric mean.",
    "",
    "\\begin{theorem}[AM--GM]",
    "For all real $a, b \\ge 0$,",
    "\\begin{equation}",
    "\\frac{a+b}{2} \\ge \\sqrt{ab}.",
    "\\end{equation}",
    "\\end{theorem}",
    "",
    "\\begin{proof}",
    "A square is never negative, so $(\\sqrt a - \\sqrt b)^2 \\ge 0$. Expanding,",
    "\\begin{align*}",
    "a - 2\\sqrt{ab} + b &\\ge 0, \\\\",
    "\\frac{a+b}{2} &\\ge \\sqrt{ab}.",
    "\\end{align*}",
    "\\end{proof}",
  ].join("\n"),
  title: "Adding one",
  steps: [
    { tex: "x+1", caption: "Start here.", transform: { kind: "write" } },
    { tex: "x+2", caption: "Change the constant.", transform: { kind: "replace", from: "1", to: "2" } },
    { tex: "x+2", caption: "Read the result.", transform: { kind: "highlight", term: "2" } },
  ],
});

export function readScratch(storage = () => globalThis.localStorage) {
  let data = null;
  try {
    data = JSON.parse(storage().getItem(key));
  } catch {
    data = null;
  }
  const text = (value, fallback) => typeof value === "string" ? value.slice(0, 200000) : fallback;
  return {
    lean: text(data?.lean, starter.lean),
    notes: text(data?.notes, starter.notes),
    title: text(data?.title, starter.title).slice(0, 160),
    steps: Array.isArray(data?.steps) ? data.steps.filter(step => step && typeof step === "object").slice(0, 20)
      : starter.steps.map(step => ({ ...step, transform: { ...step.transform } })),
    saved: data !== null,
  };
}

export function writeScratch(draft, storage = () => globalThis.localStorage) {
  try {
    const { lean, notes, title, steps } = draft;
    storage().setItem(key, JSON.stringify({ lean, notes, title, steps }));
    return true;
  } catch {
    return false;
  }
}

// A file for the viewer to save; nothing leaves the browser.
export function downloadButton(label, name, type, read) {
  const action = button(label, { class: "download" });
  action.addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([read()], { type }));
    const anchor = el("a", null, { href: url, download: name });
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  return action;
}

export const sceneJSON = draft => JSON.stringify(sceneSpec(draft.title || "My argument", draft.steps), null, 2) + "\n";

export function renderScratch(root, { hasProvider = () => false } = {}) {
  const draft = readScratch();
  const status = el("p", "", { role: "status", class: "dim" });
  const save = () => {
    status.textContent = writeScratch(draft) ? "" : "This browser keeps no drafts; download your work to keep it.";
  };
  const needsProvider = what => hasProvider()
    ? `${what} works on quests: open one from the list above.`
    : `${what} runs on a check provider, the one in your own copy of MathRPG. Download the file to use it there.`;

  // Lean
  const lean = el("section", null, { class: "scratch-lean" });
  const leanStatus = el("p", "", { role: "status" });
  const editor = proofEditor({ before: "", proof: draft.lean, after: "" }, {
    labels: { label: "Lean file (scratch.lean)", minRows: 8, maxRows: 28,
      help: "Type an abbreviation such as \\to, \\R or \\forall and press Space for the symbol. Brackets are matched at the cursor." },
    onInput(text) { draft.lean = text; save(); },
    onCheck() { leanStatus.textContent = needsProvider("Checking with Lean"); },
  });
  const check = button("Check", { "aria-disabled": "true" });
  check.addEventListener("click", () => { leanStatus.textContent = needsProvider("Checking with Lean"); });
  const leanActions = el("div", null, { class: "proof-actions" });
  leanActions.append(check, downloadButton("Download .lean", "scratch.lean", "text/plain", () => draft.lean));
  lean.append(el("h2", "Lean editor", { tabindex: "-1" }), editor.root, leanActions, leanStatus);

  // Notes
  const notesSection = el("section", null, { class: "workbench-notes" });
  const notes = el("textarea", null, { id: "scratch-notes", rows: "14", spellcheck: "false" });
  notes.value = draft.notes;
  notes.addEventListener("input", () => { draft.notes = notes.value; save(); });
  const notesStatus = el("p", "", { role: "status" });
  const typeset = button("Typeset PDF", { "aria-disabled": "true" });
  typeset.addEventListener("click", () => { notesStatus.textContent = needsProvider("Typesetting with LaTeX"); });
  const source = el("div");
  const notesActions = el("div", null, { class: "proof-actions" });
  notesActions.append(typeset, downloadButton("Download .tex", "notes.tex", "text/x-tex", () => draft.notes));
  source.append(el("label", "Notes (LaTeX source)", { for: "scratch-notes" }), notes, notesActions, notesStatus);
  const preview = notesPreview(notes);
  const side = el("div", null, { class: "notes-side" });
  side.append(preview.root);
  notesSection.append(el("h2", "Notes in LaTeX", { tabindex: "-1" }), source, side);

  // Scene
  const sceneSection = el("section", null, { class: "workbench-video" });
  const sceneView = scenePreview({ title: draft.title });
  const title = el("input", null, { id: "scene-title", maxlength: "160" });
  title.value = draft.title;
  const steps = argumentEditor(draft.steps, () => {
    draft.steps = steps.read();
    sceneView.update(draft.steps, draft.title);
    save();
  }, { onTemplate(item) { title.value = draft.title = item.title; } });
  title.addEventListener("input", () => {
    draft.title = title.value;
    sceneView.update(draft.steps, draft.title);
    save();
  });
  const titleLabel = el("label", "Scene title");
  titleLabel.append(title);
  const sceneStatus = el("p", "", { role: "status" });
  const render = button("Render video", { "aria-disabled": "true" });
  render.addEventListener("click", () => { sceneStatus.textContent = needsProvider("Rendering with Manim"); });
  const sceneActions = el("div", null, { class: "proof-actions" });
  sceneActions.append(render, downloadButton("Download scene (JSON)", "argument-scene.json", "application/json",
    () => sceneJSON(draft)));
  const panes = el("div", null, { class: "argument-pane" });
  const editorColumn = el("div");
  editorColumn.append(titleLabel, steps.root);
  panes.append(editorColumn, sceneView.root);
  sceneSection.append(el("h2", "Scene for a video (Manim)", { tabindex: "-1" }),
    el("p", "A video is a picture, not a proof. Write an argument as steps: write an expression, replace a term, " +
      "highlight a term or pause on a " +
      "caption. The preview plays the steps here; Manim renders the same scene (mathrpg-scene/1) as a video.",
    { class: "dim" }), panes, sceneActions, sceneStatus);
  draft.steps = steps.read();
  sceneView.update(draft.steps, draft.title);

  const menu = toolMenu({ lean, notes: notesSection, video: sceneSection });
  root.append(menu.root, lean, notesSection, sceneSection, status);
}

// The scratch work as the journal shows it: read-only, with links back to the workbench.
export function scratchSummary() {
  const draft = readScratch();
  const section = el("section", null, { class: "journal-scratch" });
  section.append(el("h2", "Scratch work in this browser"),
    el("p", draft.saved ? "Your latest scratch file, notes and scene." :
      "Nothing written yet; these are the workbench’s examples.", { class: "dim" }));
  const actions = el("p", null, { class: "proof-actions" });
  actions.append(link("Edit in the workbench", routeHash("workbench")),
    downloadButton("Download .lean", "scratch.lean", "text/plain", () => draft.lean),
    downloadButton("Download .tex", "notes.tex", "text/x-tex", () => draft.notes),
    downloadButton("Download scene (JSON)", "argument-scene.json", "application/json", () => sceneJSON(draft)));
  section.append(actions);
  const grid = el("div", null, { class: "journal-grid" });
  const leanCard = el("article");
  leanCard.append(el("h3", "Lean"), leanBlock(draft.lean, "Scratch Lean file"));
  const notesCard = el("article");
  const rendered = texPage(el("div", null, { class: "tex-preview" }));
  rendered.innerHTML = notesHTML(draft.notes).html;
  const notesHead = el("div", null, { class: "preview-head" });
  notesHead.append(el("h3", "Notes"), pageToggle());
  notesCard.append(notesHead, rendered);
  const sceneCard = el("article");
  const view = scenePreview({ title: draft.title });
  view.update(draft.steps, draft.title);
  sceneCard.append(el("h3", "Scene"), view.root);
  grid.append(leanCard, notesCard, sceneCard);
  section.append(grid);
  return section;
}
